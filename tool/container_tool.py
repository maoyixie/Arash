"""A tool to interact within a project's docker container."""

import os
import re
import shlex
import shutil
import subprocess as sp
import time
from pathlib import Path

import logger
from experiment import builder_runner, oss_fuzz_checkout
from experiment.benchmark import Benchmark
from experiment.builder_runner import RunResult, Stacks
from tool.base_tool import BaseTool

IDENT = re.compile(r'\b[_A-Za-z]\w*\b')
ASSIGN_RE = re.compile(r'\b([_A-Za-z]\w*)\s*(?:\[[^\]]*\])?\s*=')
DECL_RE = re.compile(
    r'\b(?:char|int|long|short|float|double|void|unsigned|signed|'
    r'uint\d+_t|int\d+_t|__m\d+|[A-Za-z_]\w+)\s+\*?\s*([^;]+);')
FOR_HEAD = re.compile(r'\s*for\s*\([^)]*\)\s*[{]?')
WHILE_HEAD = re.compile(r'\s*while\s*\([^)]*\)\s*[{]?')
IF_HEAD = re.compile(r'\s*(?:else\s+)?if\s*\([^)]*\)\s*[{]?')
SWITCH_HEAD = re.compile(r'\s*switch\s*\([^)]*\)\s*[{]?')
DO_HEAD = re.compile(r'\s*do\b\s*[{]?')
CONTROL_KW = {"if", "else", "for", "while", "switch", "do", "case", "default"}


class ProjectContainerTool(BaseTool):
  """A tool to interact within a project's docker container."""

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               tool_name: str = '',
               mod_ben_name: str = '',
               build_log_path: str = '',
               run_log_path: str = '',
               ori_code_path: str = '',
               del_comment_code_path: str = '',
               slice_ast_code_path: str = '') -> None:
    super().__init__(benchmark, trial, tool_name)
    # benchmark project folder name + 'trial id'
    self.mod_ben_name = mod_ben_name
    self.build_log_path = build_log_path
    self.run_log_path = run_log_path
    self.ori_code_path = ori_code_path
    self.del_comment_code_path = del_comment_code_path
    self.slice_ast_code_path = slice_ast_code_path
    self._create_ossfuzz_project()
    self.image_name = self._prepare_project_image()
    self.container_id = self._start_docker_container()

  def tutorial(self) -> str:
    """Constructs a tool guide tutorial for LLM agents."""
    return ''

  def _create_ossfuzz_project(self):
    """Creates an OSS-Fuzz project with new dockerfile and fuzz target.
    The new project will replicate an existing |project| but modify its
    dockerfile and overwrite the fuzz target"""
    generated_project_path = os.path.join(oss_fuzz_checkout.OSS_FUZZ_DIR,
                                          'projects', self.mod_ben_name)
    if os.path.exists(generated_project_path):
      logger.info('Using existing project for %s.',
                  generated_project_path,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)
      return

    # Replicate the existing project
    existing_project_path = os.path.join(oss_fuzz_checkout.OSS_FUZZ_DIR,
                                         'projects', self.benchmark.project)
    shutil.copytree(existing_project_path, generated_project_path)

    # Copy the fuzz target to generated_project_path
    #TODO(maoyi): should we change the fuzz target name to of_target_name?
    shutil.copyfile(
        self.benchmark.target_path,
        os.path.join(generated_project_path,
                     os.path.basename(self.benchmark.target_path)))

    # Add additional statement in dockerfile to overwrite the fuzz target.
    with open(os.path.join(generated_project_path, 'Dockerfile'), 'a') as f:
      f.write(f'\nCOPY {os.path.basename(self.benchmark.target_path)} '
              f'{self.benchmark.of_target_path}\n')

    # Copy testcase
    shutil.copyfile(
        self.benchmark.testcase_path,
        os.path.join(generated_project_path,
                     os.path.basename(self.benchmark.testcase_path)))

    # Copy CSA dir
    shutil.copytree(self.benchmark.csa_dir,
                    os.path.join(generated_project_path, 'csa'))

    # Add additional statement in dockerfile to copy testcase to /artifact,
    # clone csa, enable -g, install gdb, screen and clang-18.
    # Clang version should be matched with gcr.io/oss-fuzz-base/base-clang
    # Origin(/usr/local/bin): clang, clang++, clang-18
    # APT(/usr/local/bin): clang-18->clang-apt, clang++-18->clang++-apt
    # Ubuntu: 20.04
    #TODO(maoyi): Dangerous, handle clang version!
    with open(os.path.join(generated_project_path, 'Dockerfile'), 'a') as f:
      f.write('\nRUN mkdir -p /artifact\n'
              '\nCOPY ' + os.path.basename(self.benchmark.testcase_path) +
              ' /artifact/\n'
              '\nRUN mkdir -p /csa\n'
              '\nCOPY csa/. /csa/\n'
              '\nENV CFLAGS="${CFLAGS} -g -O0"\n'
              '\nENV CXXFLAGS="${CXXFLAGS} -g -O0"\n'
              '\nRUN apt update\n'
              '\nRUN apt install -y software-properties-common\n'
              '\nRUN add-apt-repository -y ppa:ubuntu-toolchain-r/test\n'
              '\nRUN apt update\n'
              '\nRUN apt install -y gdb screen\n'
              '\nRUN apt install -y clang-18 llvm-18-dev clang-tools-18 '
              'libclang-cpp18-dev libclang-18-dev\n'
              '\nRUN ln -sf /usr/bin/clang-18 /usr/local/bin/clang-apt\n'
              '\nRUN ln -sf /usr/bin/clang++-18 /usr/local/bin/clang++-apt\n')

  # TODO(maoyi): clear image after all pipelines done.
  def _prepare_project_image(self) -> str:
    """Prepares the project's OSS-Fuzz docker image and returns the image name.
    """
    image_name = f'gcr.io/oss-fuzz/{self.mod_ben_name}'
    if oss_fuzz_checkout.image_exists(image_name):
      logger.info('Using existing project image for %s',
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)
      return image_name
    logger.info('Unable to find existing project image for %s',
                self.mod_ben_name,
                ben_name=self.benchmark.ben_name,
                trial=self.trial)

    # Build the image
    command = [
        'docker', 'build', '-t', image_name,
        os.path.join(oss_fuzz_checkout.OSS_FUZZ_DIR, 'projects',
                     self.mod_ben_name)
    ]
    with open(self.build_log_path, 'a+') as log_file:
      try:
        logger.info('Building project image for %s',
                    self.mod_ben_name,
                    ben_name=self.benchmark.ben_name,
                    trial=self.trial)
        start_time = time.time()
        sp.run(command,
               cwd=oss_fuzz_checkout.OSS_FUZZ_DIR,
               stdin=sp.DEVNULL,
               stdout=log_file,
               stderr=sp.STDOUT,
               check=True)
        duration = time.time() - start_time
        log_file.write(
            f'\nBuild time for {self.mod_ben_name}: {duration:.2f} seconds\n')
        log_file.flush()
        logger.info('Successfully build project image for %s',
                    self.mod_ben_name,
                    ben_name=self.benchmark.ben_name,
                    trial=self.trial)
        return image_name
      except sp.CalledProcessError:
        logger.info('Failed to build image for %s',
                    self.mod_ben_name,
                    ben_name=self.benchmark.ben_name,
                    trial=self.trial)
        return ''

  # TODO(maoyi): clear container after all pipelines done.
  def _start_docker_container(self) -> str:
    """Runs the project's OSS-Fuzz image as a background container and returns
    the container ID."""
    if not self.image_name:
      return ''

    outdir = get_build_artifact_dir(self.mod_ben_name, 'out')
    workdir = get_build_artifact_dir(self.mod_ben_name, 'work')
    workspacedir = get_build_artifact_dir(self.mod_ben_name, 'workspace')
    # The default setting of fuzzing engine is libfuzzer.
    # TODO(maoyi): add '--rm'
    run_container_command = [
        'docker', 'run', '-d', '-t', '--privileged', '--entrypoint=/bin/bash',
        '--name', f'{self.mod_ben_name}', '-e',
        f'FUZZING_LANGUAGE={self.benchmark.language}', '-v', f'{outdir}:/out',
        '-v', f'{workdir}:/work', '-v', f'{workspacedir}:/workspace',
        self.image_name
    ]
    # Avoid permissions errors.
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    os.makedirs(workspacedir, exist_ok=True)

    try:
      result = sp.run(run_container_command,
                      cwd=oss_fuzz_checkout.OSS_FUZZ_DIR,
                      stdin=sp.DEVNULL,
                      stdout=sp.PIPE,
                      stderr=sp.STDOUT,
                      check=True,
                      text=True)
      with open(self.build_log_path, 'a+') as log_file:
        log_file.write(result.stdout)
      logger.info('Successfully launch project container for %s',
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)
      # Return the container ID
      return result.stdout.strip()
    except sp.CalledProcessError:
      logger.info('Failed to launch container for %s',
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)
      return ''

  def _execute_command(self,
                       command: list[str],
                       in_container: bool = False) -> sp.CompletedProcess:
    """Executes the |command| in subprocess and log output."""
    result = sp.run(command,
                    stdout=sp.PIPE,
                    stderr=sp.PIPE,
                    check=False,
                    text=True)

    if in_container:
      logger.debug(
          'Executing command (%s) in container %s: Return code %d. STDOUT: %s, '
          'STDERR: %s',
          command,
          self.container_id,
          result.returncode,
          result.stdout,
          result.stderr,
          ben_name=self.benchmark.ben_name,
          trial=self.trial)
    else:
      logger.debug(
          'Executing command (%s): Return code %d. STDOUT: %s, '
          'STDERR: %s',
          command,
          result.returncode,
          result.stdout,
          result.stderr,
          ben_name=self.benchmark.ben_name,
          trial=self.trial)
    return result

  def execute(self, command: str) -> sp.CompletedProcess:
    """Executes the |command| in the container and returns the output."""
    logger.debug('Executing command (%s) in %s: ',
                 command,
                 self.container_id,
                 ben_name=self.benchmark.ben_name,
                 trial=self.trial)
    execute_command_in_container = [
        'docker', 'exec', self.container_id, '/bin/bash', '-c', command
    ]
    process = self._execute_command(execute_command_in_container, True)
    process.args = command
    return process

  def _q(self, s: str) -> str:
    return shlex.quote(s)

  def _build_slice_cmd(self, func: str, file_: str, line: int) -> str:
    """Generate a "single-line Bash command" to:
    1. Use awk to trace back from the file to find the line number
    of the last occurrence of "func(" before the target line *line*
    (i.e. the function declaration line).
    2. Use sed to print the source code [function declaration line, line].
    Convention: The caller ensures that line > 0;
    if line == 0, the frame has been filtered out."""
    func_regex = re.escape(func) + r'[[:space:]]*\('
    pat_arg = self._q(func_regex)
    file_arg = self._q(file_)

    return (
        # Step 1: awk backtracks to locate function declaration
        f"start=$(awk -v tgt={line} -v pat={pat_arg} "
        "'NR < tgt && $0 ~ pat {s = NR} END {print s}' "
        f"{file_arg}); "
        # If no match is found, fallback → line 1 of the file
        '[ -z "$start" ] && start=1; '
        # Step 2: sed cut pieces
        f'sed -n "${{start}},{line}p" {file_arg}')

  def extract_code_in_first_stack(self, stacks: Stacks) -> bool:
    """Slice the source code according to the first call stack.
    Return True if successful; return False if at least one frame
    fails to execute the command."""
    if not stacks or not stacks[0]:
      return False

    # Skip line number equals to 0
    first_stack = [fr for fr in stacks[0] if fr[2] > 0]
    if not first_stack:
      return False

    flag = True
    with open(self.ori_code_path, 'w', encoding='utf-8') as f_out:
      # The bottom frame (LLVMFuzzerTestOneInput) is written first
      rev_stack = list(reversed(first_stack))
      for idx, (func, file_, line, _) in enumerate(rev_stack):
        cmd = self._build_slice_cmd(func, file_, line)
        proc = self.execute(cmd)

        if proc.returncode != 0:
          flag = False
          # Also write the error to the file
          f_out.write(f"/* ERROR ({proc.returncode}) executing: {cmd}\n"
                      f"{proc.stderr.strip()}\n*/\n")
          continue

        snippet = proc.stdout.rstrip("\n")
        f_out.write(snippet)

        if idx != len(rev_stack) - 1:
          f_out.write("\n\n--------------------\n\n")

    return flag

  def strip_code(self) -> bool:
    """• Remove comments, leading/trailing whitespace
    • Remove all normal blank lines
    • The only blank line condition to keep:
    Previous or next line == '--------------------'"""
    try:
      src = Path(self.ori_code_path)
      dst = Path(self.del_comment_code_path)
      code = src.read_text(encoding="utf-8", errors="ignore")

      # Delete block comment
      code = re.sub(r"/\*.*?\*/",
                    lambda m: "\n" * m.group(0).count("\n"),
                    code,
                    flags=re.S)
      # Delete single line comment
      code = re.sub(r"//.*", "", code)
      # Remove trailing whitespace
      lines = [ln.rstrip() for ln in code.splitlines()]
      # Handle blank lines, only keep them when adjacent to
      # dashed line
      out = []
      for idx, ln in enumerate(lines):
        if ln.strip() == "":
          prev_dash = idx > 0 and \
            lines[idx - 1].strip() == "--------------------"
          next_dash = idx + 1 < len(lines) and lines[
              idx + 1].strip() == "--------------------"
          if prev_dash or next_dash:
            out.append("")  # Keep blank line
        else:
          out.append(ln)

      clean = "\n".join(out)
      dst.write_text(clean, encoding="utf-8")
      return True
    except Exception as e:
      logger.error(f'Failed to strip code: {e}',
                   ben_name=self.benchmark.ben_name,
                   trial=self.trial)
      return False

  def idents(self, s: str) -> set[str]:
    return set(IDENT.findall(s))

  def _base_lvalue_ident(self, lhs: str) -> str | None:
    """Best-effort base identifier of an lvalue.
    Examples:
      - "*p"      -> "p"
      - "p->f"    -> "p"
      - "p.f"     -> "p"
      - "buf[i]"  -> "buf"
    """
    lhs = lhs.strip()
    # Drop common unary prefixes.
    lhs = re.sub(r'^[\s\(\)\*&]+', '', lhs)
    m = IDENT.search(lhs)
    if not m:
      return None
    name = m.group(0)
    return None if name in CONTROL_KW else name

  def _split_assignment(self, ln: str) -> tuple[str, str] | None:
    """Split a line into (lhs, rhs) for a simple assignment.
    Heuristic: find the first '=' that is not part of '==', '!=', '<=', '>=',
    and not a shift-assign '<<='/'>>='.
    This is intentionally lightweight and may miss complex cases.
    """
    # Fast path: if no '=' present, not an assignment.
    if '=' not in ln:
      return None
    # Skip obvious non-assign comparisons early.
    # We'll still scan for a standalone '='.
    for i, ch in enumerate(ln):
      if ch != '=':
        continue
      prev = ln[i - 1] if i > 0 else ''
      nxt = ln[i + 1] if i + 1 < len(ln) else ''
      # Not an assignment operator.
      if prev in ('=', '!', '<', '>') or nxt == '=':
        continue
      # Not shift-assign (<<=, >>=)
      if prev == '<' and i >= 2 and ln[i - 2] == '<':
        continue
      if prev == '>' and i >= 2 and ln[i - 2] == '>':
        continue
      lhs = ln[:i].strip()
      rhs = ln[i + 1:].strip()
      if not lhs or not rhs:
        return None
      return lhs, rhs
    return None

  def add_loop_header(self, idx, lines, keep):
    """Backtrack to find the for/while header, keep the header
    line and the following '{'"""
    depth = 0
    for j in range(idx, -1, -1):
      depth += lines[j].count('}') - lines[j].count('{')
      if FOR_HEAD.match(lines[j]) or WHILE_HEAD.match(lines[j]):
        keep.add(j)
        if not lines[j].strip().endswith('{'):
          if j + 1 < len(lines) and lines[j + 1].strip() == '{':
            keep.add(j + 1)
        break

  def _brace_depths(self, lines: list[str]) -> list[int]:
    """Compute a simple curly-brace nesting depth per line.
    depths[i] is the depth at the *start* of line i."""
    depths: list[int] = []
    depth = 0
    for ln in lines:
      depths.append(depth)
      depth += ln.count('{') - ln.count('}')
      depth = max(depth, 0)
    return depths

  def _extract_control_condition_idents(self, header_line: str) -> set[str]:
    """Extract identifier tokens from the control condition (inside parens).
    This is intentionally lightweight (no CFG/PDG parsing)."""
    m = re.search(r'\((.*)\)', header_line)
    if not m:
      return set()
    toks = self.idents(m.group(1))
    return {t for t in toks if t not in CONTROL_KW}

  def add_enclosing_control_header(self, idx: int, lines: list[str],
                                   keep: set[int], work: set[str],
                                   depths: list[int]) -> None:
    """Keep the nearest enclosing control-structure header (if/for/while/
    switch/do-while) and add its condition identifiers into |work|.

    Minimal-cost control-dependency approximation:
    - When a statement is kept due to data dependency, include its enclosing
      control predicate, and treat identifiers in the predicate as additional
      data dependencies to slice backwards for.
    """
    if idx <= 0 or idx >= len(lines):
      return

    target_depth = depths[idx]
    if target_depth <= 0:
      return

    # Find the nearest header that opens the immediate enclosing block.
    for j in range(idx - 1, -1, -1):
      if depths[j] != target_depth - 1:
        continue

      ln = lines[j].strip()
      if not ln:
        continue

      is_control = (IF_HEAD.match(ln) or FOR_HEAD.match(ln) or
                    WHILE_HEAD.match(ln) or SWITCH_HEAD.match(ln) or
                    DO_HEAD.match(ln))
      if not is_control:
        continue

      keep.add(j)
      # Keep the following '{' if the header doesn't include it.
      if not ln.endswith('{'):
        k = j + 1
        while k < len(lines) and not lines[k].strip():
          k += 1
        if k < len(lines) and lines[k].strip() == '{':
          keep.add(k)

      # Add condition identifiers for if/for/while/switch.
      if IF_HEAD.match(ln) or FOR_HEAD.match(ln) or WHILE_HEAD.match(
          ln) or SWITCH_HEAD.match(ln):
        work |= self._extract_control_condition_idents(ln)

      # Special-case do-while: the condition lives in the trailing
      # `while (cond);` line after the block closes.
      if DO_HEAD.match(ln):
        depth = target_depth - 1
        k = j + 1
        while k < len(lines):
          depth += lines[k].count('{') - lines[k].count('}')
          if depth == target_depth - 1 and lines[k].strip().startswith(
              'while') and re.search(r'\)\s*;', lines[k]):
            keep.add(k)
            work |= self._extract_control_condition_idents(lines[k])
            break
          k += 1

      break

  def _find_sink(self, lines: list[str]) -> int | None:
    """Find the sink line in a code block.
    The sink is defined as the last non-empty, non-brace line.
    This line serves as the starting point for backward slicing.
    Args:
        lines (list[str]): The code block split into lines.
    Returns:
        int | None: The index of the sink line, or None if not found."""
    for idx in range(len(lines) - 1, -1, -1):
      txt = lines[idx].strip()
      if txt and txt not in ("{", "}"):
        return idx
    return None

  def _reverse_slice_indices(self, lines: list[str], sink: int) -> set[int]:
    """Perform reverse data dependency slicing from the sink line.
    Traces variable usage backwards through the code block by analyzing
    assignments and declarations. If a slice line is part of a loop or
    conditional block, the enclosing header is also preserved.
    Args:
        lines (list[str]): Code block split into lines.
        sink (int): Index of the sink line.
    Returns:
        set[int]: Indices of lines to keep based on slicing criteria."""
    work = self.idents(lines[sink])
    keep = {sink}
    depths = self._brace_depths(lines)

    brace_depth = 0
    i = sink - 1
    while i >= 0:
      ln = lines[i]
      brace_depth += ln.count('}') - ln.count('{')

      hit = False
      # Assignment heuristic:
      # Previously: only matched "var =" via ASSIGN_RE and checked var in work.
      # Now: split lhs/rhs and treat it as a hit if idents(lhs) intersects work.
      # This captures common pointer/field/index writes: "*p = ...", 
      # "p->f = ...", "buf[i] = ...".
      assign = self._split_assignment(ln)
      if assign:
        lhs, rhs = assign
        lhs_ids = {t for t in self.idents(lhs) if t not in CONTROL_KW}
        base = self._base_lvalue_ident(lhs)
        if base:
          lhs_ids.add(base)
        if lhs_ids & work:
          hit = True
          work |= {t for t in self.idents(rhs) if t not in CONTROL_KW}
      else:
        d = DECL_RE.match(ln)
        if d and (work & self.idents(d.group(1))):
          hit = True

      if hit:
        keep.add(i)
        # Minimal control dependency: keep enclosing control header(s) and
        # treat condition variables as additional dependencies.
        self.add_enclosing_control_header(i, lines, keep, work, depths)

      i -= 1
    return keep

  def _balance_braces(self, lines: list[str], keep: set[int]) -> None:
    """Ensure that all kept lines have balanced curly braces.
    Tracks open `{` and close `}` braces among kept lines, and includes
    matching brace lines to maintain syntactic validity of the sliced code.
    Args:
        lines (list[str]): Full list of code lines.
        keep (set[int]): Indices of lines marked for retention."""
    stack = []
    for idx, ln in enumerate(lines):
      if idx in keep:
        if '{' in ln:
          stack.append(idx)
        if '}' in ln and stack:
          keep.add(idx)
          stack.pop()

  def slice_ast(self) -> bool:
    """• Input: 1_stripped.log (stripped by
    "empty lines\n--------------------\nempty lines")
    • Skip the first function section - keep without slicing
    • For each subsequent function section:
    • sink = last non-empty line
    • Reverse data dependency slicing (recognize assignments,
    array writes, pointer writes, multiple variable declarations)
    • If the line is in a for/while block, keep it together with
    the block header line and the matching { }
    • Output: 1_slice.log
    - No empty line after the function header
    - 1 empty line above and below the delimiter dash"""
    try:
      src = Path(self.del_comment_code_path)
      dst = Path(self.slice_ast_code_path)
      out_chunks = []
      text = src.read_text()
      chunks = re.split(r"\n-{20}\n", text)

      for chunk_index, chunk in enumerate(chunks):
        chunk = chunk.strip("\n")
        if not chunk.strip():
          continue

        if chunk_index == 0:
          out_chunks.append(chunk.rstrip())
          continue

        brace = chunk.find("{")
        if brace == -1:
          out_chunks.append(chunk.rstrip())
          continue

        head = chunk[:brace].rstrip("\n").splitlines()
        body = chunk[brace:].splitlines()
        lines = head + body

        sink = self._find_sink(lines)
        if sink is None:
          out_chunks.append(chunk.rstrip())
          continue

        keep = self._reverse_slice_indices(lines, sink)
        self._balance_braces(lines, keep)

        body_kept = [lines[i].rstrip() for i in sorted(keep)]
        out_chunks.append("\n".join(head + body_kept).rstrip())

      result = "\n\n--------------------\n\n".join(out_chunks) + "\n"
      dst.write_text(result)
      return True
    except Exception as e:
      logger.error(f'Failed to slice code: {e}',
                   ben_name=self.benchmark.ben_name,
                   trial=self.trial)
      return False

  def reproduce_crash(self, of_target_name: str) -> RunResult:
    """Executes fuzz target with testcase in the container and verifies
    whether it is the same crash."""
    reproduce_command = [
        'docker', 'exec', self.container_id, '/bin/bash', '-c',
        f'/out/{of_target_name} /artifact/testcase'
    ]

    result = sp.run(reproduce_command,
                    cwd=oss_fuzz_checkout.OSS_FUZZ_DIR,
                    stdin=sp.DEVNULL,
                    stdout=sp.PIPE,
                    stderr=sp.PIPE,
                    check=False,
                    text=True,
                    encoding='utf-8',
                    errors='replace')
    with open(self.run_log_path, 'a+') as log_file:
      log_file.write(result.stdout)
      log_file.write(result.stderr)

    if result.returncode == 0:
      logger.info('Failed to trigger crash in %s',
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)
      return RunResult(stdout=result.stdout, stderr=result.stderr)

    symptom, crash_info, crash_stack, crash_func = \
      builder_runner.parse_libfuzzer_logs(
        self.run_log_path, self.benchmark.project,
        ben_name=self.benchmark.ben_name, trial=self.trial)

    # target_stacks: new target stacks for code
    match_crash_stack, pre_judge, new_target_stacks, ben_target_stacks = \
      builder_runner.analyze_crash_stack(
        crash_stack, self.benchmark.crash_stack, self.benchmark.ben_name,
        self.benchmark.proj_folder_name_in_docker, self.trial)

    if not match_crash_stack:
      logger.info('Crash stack mismatch: \nNEW: \n%s \nVS \nOLD: \n%s \n\
                  Failed to reproduce crash in %s',
                  self.benchmark.crash_stack,
                  crash_stack,
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)

    return RunResult(
        crash=True,
        match=match_crash_stack,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
        symptom=symptom,
        crash_info=crash_info,
        crash_stack=crash_stack,
        crash_func=crash_func,
        pre_judge=pre_judge,
        new_target_stacks=new_target_stacks,
        ben_target_stacks=ben_target_stacks,
    )

  def terminate(self) -> bool:
    """Terminates the container."""
    terminate_container_command = ['docker', 'stop', self.container_id]
    result = self._execute_command(terminate_container_command)
    return result.returncode == 0


def get_build_artifact_dir(generated_project: str, build_artifact: str) -> str:
  """Returns the |build_artifact| absolute directory path for
  |generated_project|."""
  return os.path.join(oss_fuzz_checkout.OSS_FUZZ_DIR, 'build', build_artifact,
                      generated_project)
