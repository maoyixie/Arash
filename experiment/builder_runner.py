"""Project builder and runner."""

import dataclasses
import os
import re
from collections import defaultdict, namedtuple
from typing import List, Optional, Tuple

import logger
from experiment.fuzz_target_error import SemanticCheckResult

LIBFUZZER_MODULES_LOADED_REGEX = re.compile(
    r'^INFO:\s+Loaded\s+\d+\s+(modules|PC tables)\s+\((\d+)\s+.*\).*')
LIBFUZZER_COV_REGEX = re.compile(r'.*cov: (\d+) ft:')
LIBFUZZER_CRASH_TYPE_REGEX = re.compile(r'.*Test unit written to.*')
LIBFUZZER_COV_LINE_PREFIX = re.compile(r'^#(\d+)')
LIBFUZZER_STACK_FRAME_LINE_PREFIX = re.compile(r'^\s+#\d+')
CRASH_EXCLUSIONS = re.compile(r'.*(slow-unit-|timeout-|leak-|oom-).*')
CRASH_STACK_WITH_SOURCE_INFO = re.compile(r'in.*:\d+:\d+$')
# Regex for extract function name.
FUNC_NAME = re.compile(r'(?:^|\s|\b)([\w:]+::)*(\w+)(?:<[^>]*>)?(?=\(|$)')
# Regex for extract line number,
LINE_NUMBER = re.compile(r':(\d+):')

LIBFUZZER_LOG_STACK_FRAME_LLVM = '/src/llvm-project/compiler-rt'
LIBFUZZER_LOG_STACK_FRAME_LLVM2 = '/work/llvm-stage2/projects/compiler-rt'
LIBFUZZER_LOG_STACK_FRAME_CPP = '/usr/local/bin/../include/c++'

EARLY_FUZZING_ROUND_THRESHOLD = 3

ParseResult = namedtuple('ParseResult',
                         ['symptom', 'crash_info', 'crash_stack', 'crash_func'])
AnalyzeResult = namedtuple('AnalyzeResult', [
    'match_crash_stack', 'pre_judge', 'new_target_stacks_for_code',
    'benchmark_target_stacks_for_code'
])
Frame = Tuple[str, str, int, int]  # (func, file, line, col)
Stack = List[Frame]
Stacks = List[Stack]
FRAME_RE = re.compile(
    r"""
        ^\s*
        (?P<func>[^\s/]+)            # Function name: to the first space or /
        \s+
        (?P<file>[^:]+?)             # File path: to the first colon (if any)
        (?:                          # line(optional)
            :(?P<line>\d+)
            (?: :(?P<col>\d+) )?     # col(optional)
        )?
        \s*$
    """,
    re.X,
)


@dataclasses.dataclass
class BuildResult:
  """Results of compilation & link."""

  compile_succeed: bool = False
  binary_exist: bool = False
  returncode: int = 0
  stdout: str = ''
  stderr: str = ''

  def to_dict(self):
    return dataclasses.asdict(self)


@dataclasses.dataclass
class RunResult:
  """Results of reproduction & new fuzz target execution."""

  crash: bool = False
  match: bool = False  # For prep stage only
  returncode: int = 0
  stdout: str = ''
  stderr: str = ''
  symptom: str = ''
  crash_info: str = ''
  crash_stack: Optional[list[list[str]]] = None
  crash_func: Optional[dict] = None
  pre_judge: Optional[
      bool] = None  # False -> False bug, for not entering project
  # include LLVMFuzzerTestOneInput
  new_target_stacks: Optional[list[list[str]]] = None
  ben_target_stacks: Optional[list[list[str]]] = None

  def to_dict(self):
    return dataclasses.asdict(self)


@dataclasses.dataclass
class EnvInfo:
  """Information of container environment."""

  mod_ben_name: str = ''
  image_name: str = ''
  container_id: str = ''

  def to_dict(self):
    return dataclasses.asdict(self)


def parse_stacks_from_libfuzzer_logs(lines: list[str]) -> list[list[str]]:
  """Parses stack traces from libFuzzer logs."""
  stacks = []

  # A stack -> a sequence of stack frame lines.
  stack, stack_parsing = [], False
  for line in lines:
    is_stack_frame_line = LIBFUZZER_STACK_FRAME_LINE_PREFIX.match(
        line) is not None
    if (not stack_parsing) and is_stack_frame_line:
      # First line.
      stack_parsing = True
      stack = [line.strip()]
    elif stack_parsing and is_stack_frame_line:
      # Middle line(s).
      stack.append(line.strip())
    elif stack_parsing and (not is_stack_frame_line):
      # Last line.
      stack_parsing = False
      stacks.append(stack)

  # Last stack.
  if stack_parsing:
    stacks.append(stack)

  return stacks


def extract_target_stacks_from_stacks(
    stacks: list[list[str]]) -> list[list[str]]:
  """Extracts stack frames above 'LLVMFuzzerTestOneInput'."""
  target_stacks = []

  for stack in stacks:
    frames = []
    for frame in stack:
      # Stop at LLVMFuzzerTestOneInput and exclude it
      if "LLVMFuzzerTestOneInput" in frame:
        break
      # Extract the part after " in " (skip the line number part)
      if " in " in frame:
        frames.append(frame.split(" in ", 1)[1])
    target_stacks.append(frames)

  return target_stacks


def extract_target_stacks_from_stacks_for_code(
    stacks: list[list[str]]) -> Optional[list[list[str]]]:
  """Extracts stack frames above 'LLVMFuzzerTestOneInput'(included) without
  non-proj frames."""
  target_stacks = []

  for stack in stacks:
    frames = []
    for frame in stack:
      # Stop at LLVMFuzzerTestOneInput and include it
      if "LLVMFuzzerTestOneInput" in frame:
        frames.append(frame.split(" in ", 1)[1])
        break
      # Extract the part after " in " (skip the line number part)
      if " in " in frame:
        frames.append(frame.split(" in ", 1)[1])
    target_stacks.append(frames)

  if all(len(f) == 0 for f in target_stacks):
    return None

  return target_stacks


def parse_func_from_stacks(project_name: str, stacks: list[list[str]],
                           ben_name: str, trial: int) -> dict:
  """Parses project functions from stack traces."""
  func_info = defaultdict(set)

  for stack in stacks:
    for line in stack:
      # Use 3 spaces to divide each line of crash info into four parts.
      # Only parse the fourth part, which includes the function name,
      # file path, and line number.
      parts = line.split(' ', 3)
      if len(parts) < 4:
        continue
      func_and_file_path = parts[3]
      if project_name not in func_and_file_path:
        continue
      func_name, _, file_path = func_and_file_path.partition(' /')
      if func_name == 'LLVMFuzzerTestOneInput':
        line_match = LINE_NUMBER.search(file_path)
        if line_match:
          line_number = int(line_match.group(1))
          func_info[func_name].add(line_number)
        else:
          logger.warning('Failed to parse line number from %s in project %s',
                         func_name,
                         project_name,
                         ben_name=ben_name,
                         trial=trial)
        break
      if project_name in file_path:
        func_match = FUNC_NAME.search(func_name)
        line_match = LINE_NUMBER.search(file_path)
        if func_match and line_match:
          func_name = func_match.group(2)
          line_number = int(line_match.group(1))
          func_info[func_name].add(line_number)
        else:
          logger.warning('Failed to parse function name from %s in project %s',
                         func_name,
                         project_name,
                         ben_name=ben_name,
                         trial=trial)

  return {k: list(v) for k, v in func_info.items()}


def parse_libfuzzer_logs(file_path: str, proj_folder_name_in_docker: str,
                         ben_name: str, trial: int) -> ParseResult:
  """Parses libFuzzer logs."""
  if not os.path.isfile(file_path):
    logger.error('File %s does not exist or is not accessible.',
                 file_path,
                 ben_name=ben_name,
                 trial=trial)
    return ParseResult(symptom='', crash_info='', crash_stack=[], crash_func={})

  try:
    with open(file_path, 'rb') as log_handle:
      lines = None
      try:
        fuzzlog = log_handle.read(-1)
        # Some crashes can mess up the libfuzzer output and raise decode error.
        fuzzlog = fuzzlog.decode('utf-8', errors='ignore')
        lines = fuzzlog.split('\n')
      except MemoryError as e:
        # Some logs from abnormal fuzz targets are too large to be parsed.
        logger.error('%s is too large to parse: %s',
                     log_handle.name,
                     e,
                     ben_name=ben_name,
                     trial=trial)
        return ParseResult(symptom='',
                           crash_info='',
                           crash_stack=[],
                           crash_func={})

      symptom = SemanticCheckResult.extract_symptom(fuzzlog)
      crash_info = SemanticCheckResult.extract_crash_info(fuzzlog)
      crash_stack = parse_stacks_from_libfuzzer_logs(lines)
      crash_func = parse_func_from_stacks(proj_folder_name_in_docker,
                                          crash_stack, ben_name, trial)

      return ParseResult(symptom, crash_info, crash_stack, crash_func)

  except (FileNotFoundError, IOError, MemoryError) as e:
    logger.error('Error reading file %s: %s',
                 file_path,
                 e,
                 ben_name=ben_name,
                 trial=trial)
    return ParseResult(symptom='', crash_info='', crash_stack=[], crash_func={})


def analyze_crash_stack(new_crash_stacks: list[list[str]],
                        benchmark_crash_stacks: list[list[str]],
                        benchmark_name: str, proj_folder_name_in_docker: str,
                        trial: int) -> AnalyzeResult:
  """Checks whether enter proj logic. Considered as reproduce successfully
  if both (not) enter proj logic. Pre-judge as False bug if both not enter
  proj logic."""
  if not new_crash_stacks:
    logger.info('New crash stack is empty',
                ben_name=benchmark_name,
                trial=trial)
    return AnalyzeResult(False, None, None, None)

  if len(new_crash_stacks) != len(benchmark_crash_stacks):
    logger.warning("Crash stack num mismatch: NEW:%d VS OLD:%d",
                   len(new_crash_stacks),
                   len(benchmark_crash_stacks),
                   ben_name=benchmark_name,
                   trial=trial)
    return AnalyzeResult(False, None, None, None)

  new_target_stacks_for_code = extract_target_stacks_from_stacks_for_code(
      new_crash_stacks)
  benchmark_target_stacks_for_code = extract_target_stacks_from_stacks_for_code(
      benchmark_crash_stacks)
  new_target_stacks = extract_target_stacks_from_stacks(new_crash_stacks)
  benchmark_target_stacks = extract_target_stacks_from_stacks(
      benchmark_crash_stacks)

  new_target_stacks_enter_proj_flags = []
  new_one_frames_above_llvmfuzzertestoneinput = []
  benchmark_target_stacks_enter_proj_flags = []
  benchmark_one_frames_above_llvmfuzzertestoneinput = []
  for new_target_stack, benchmark_target_stack in zip(new_target_stacks,
                                                      benchmark_target_stacks):
    if len(new_target_stack) != len(benchmark_target_stack):
      logger.warning("Crash stack length(above 'LLVMFuzzerTestOneInput') " \
                     "mismatch: NEW:%d VS OLD:%d",
                  len(new_target_stack),
                  len(benchmark_target_stack),
                  ben_name=benchmark_name,
                  trial=trial)
    # Each stack marks whether it enters the project logic
    for new_target_frame in new_target_stack:
      if proj_folder_name_in_docker in new_target_frame:
        new_target_stacks_enter_proj_flags.append(True)
        break
    else:  # If for did not break
      new_target_stacks_enter_proj_flags.append(False)
    for benchmark_target_frame in benchmark_target_stack:
      if proj_folder_name_in_docker in benchmark_target_frame:
        benchmark_target_stacks_enter_proj_flags.append(True)
        break
    else:  # If for did not break
      benchmark_target_stacks_enter_proj_flags.append(False)
    # Saves one frame above 'LLVMFuzzerTestOneInput'
    if len(new_target_stack) >= 1:
      new_one_frames_above_llvmfuzzertestoneinput.append(new_target_stack[-1])
    if len(benchmark_target_stack) >= 1:
      benchmark_one_frames_above_llvmfuzzertestoneinput.append(
          benchmark_target_stack[-1])

  new_target_stacks_enter_proj_final = True in \
    new_target_stacks_enter_proj_flags
  benchmark_target_stacks_enter_proj_final = True in \
    benchmark_target_stacks_enter_proj_flags
  if new_target_stacks_enter_proj_final != \
    benchmark_target_stacks_enter_proj_final:
    logger.info("Crash stack enter project logic mismatch: \n" \
                "NEW: %s VS OLD: %s \n",
                new_target_stacks_enter_proj_flags,
                benchmark_target_stacks_enter_proj_flags,
                ben_name=benchmark_name,
                trial=trial)
    return AnalyzeResult(False, None, new_target_stacks_for_code,
                         benchmark_target_stacks_for_code)
  # Not enter project logic
  # Not compare stack frame above 'LLVMFuzzerTestOneInput's
  # Considered as reproduce successfully
  # TODO(maoyi): not robust, to be improved
  # Because the situation is complicated, LLM can be used to judge
  if new_target_stacks_enter_proj_final is False:
    logger.info("Crash stack both not enter project logic. Considered as \
        reproduce successfully. Pre-judge is False bug. \n",
                ben_name=benchmark_name,
                trial=trial)
    return AnalyzeResult(True, False, new_target_stacks_for_code,
                         benchmark_target_stacks_for_code)
  # Enter project logic
  # Not compare stack frame above 'LLVMFuzzerTestOneInput's
  # Considered as reproduce successfully
  # TODO(maoyi): not robust, to be improved
  # Because the situation is complicated, LLM can be used to judge
  logger.info("Crash stack both enter project logic. Considered as \
        reproduce successfully. Pre-judge is None. \n",
              ben_name=benchmark_name,
              trial=trial)
  return AnalyzeResult(True, None, new_target_stacks_for_code,
                       benchmark_target_stacks_for_code)


def _parse_frame(frame_str: str) -> Optional[Frame]:
  """Example: 'foo /path/file.c:123:45' → ('foo','/path/file.c',123,45).
    If the row/column number is missing, it is set to 0;
    if the complete match fails, None is returned."""
  m = FRAME_RE.match(frame_str)
  if not m:
    return None

  func = m.group("func")
  file_ = m.group("file").strip()
  line = int(m.group("line") or 0)
  col = int(m.group("col") or 0)
  return func, file_, line, col


def normalize_and_filter_target_stacks(raw_stacks: List[List[str]],
                                       label: str) -> Stacks:
  """1.Parses the frame string into (func, file, line, col)
  2.For each call stack, only keeps:
    - LLVMFuzzerTestOneInput itself
    - and the frames above it with the same <project_label> in the file path
  3.Returns a new Stacks structure"""
  processed: Stacks = []

  for raw_stack in raw_stacks:
    parsed_frames: List[Frame] = [
        fr for s in raw_stack if (fr := _parse_frame(s))
    ]
    if not parsed_frames:
      processed.append([])  # Keep the same length as the input
      continue

    # Find the location of LLVMFuzzerTestOneInput (usually the last one)
    try:
      fuzz_idx = next(i for i, fr in enumerate(parsed_frames)
                      if fr[0] == "LLVMFuzzerTestOneInput")
    except StopIteration:
      # In rare cases, not found; the entire stack is returned as is
      processed.append(parsed_frames)
      continue

    # Keep fuzz_idx and after (theoretically nothing else after)
    trimmed: Stack = [parsed_frames[fuzz_idx]]

    # Traverse the frame before fuzz_idx upwards,
    # if the file path contains label, keep it
    # Reverse to keep the original stack order
    for fr in parsed_frames[:fuzz_idx][::-1]:
      if label in fr[1]:
        # Insert forward, keep stack order
        trimmed.insert(0, fr)
    processed.append(trimmed)

  return processed
