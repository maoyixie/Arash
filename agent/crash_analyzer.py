"""An LLM agent to analyze and provide insight of a fuzz target's runtime crash.
"""

import os
import re
import subprocess as sp
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import logger
from agent.base_agent import BaseAgent
from llm_toolkit import prompt_builder
from llm_toolkit.prompts import Prompt
from results import AnaResult, PreResult, Result
from tool.gdb_tool import GDBTool

MAX_ROUND = 50
CSA_FRAME_PATTERN = re.compile(r'in LLVMFuzzerTestOneInput\s+(.+):(\d+):\d+')
BUGS_FOUND_RE = re.compile(
    r"scan-build:\s+(\d+)\s+bugs?\s+found\.",  # Catch 'n bugs found.'
    re.IGNORECASE,
)
ERROR_LINE_RE = re.compile(r'(.+?):(\d+):(\d+): (error|warning): (.+?) \[(.+)]')


@dataclass
class CSABug:
  """Represents a bug reported by Clang Static Analyzer (CSA)."""
  file_path: str
  line: int
  column: int
  severity: str
  msg: str
  checker_id: str
  code: str

  def __str__(self):
    return (f"[{self.msg}] at {self.file_path}:{self.line}:{self.column}\n"
            f"Checker_id: {self.checker_id}\n"
            f"Code: {self.code}\n"
            f"Severity: {self.severity}\n")


class CrashAnalyzer(BaseAgent):
  """The Agent to analyze a runtime crash and provide insight to fuzz target."""

  def _initial_prompt(self, result: PreResult) -> Prompt:
    """Constructs initial prompt of crash analyzer agent."""
    default_prompt_builder = prompt_builder.DefaultTemplateBuilder(
        model=self.llm,
        ben_name=self.ben_name,
        trial=self.trial,
        benchmark=result.benchmark)
    if result.selected_label == 'ben':
      crash_info = result.benchmark.crash_info
    else:  # 'new'
      crash_info = result.run_result.crash_info
    prompt = default_prompt_builder.build_ana_prompt(
        result.benchmark.target_code, crash_info)

    return prompt

  def _initial_code_prompt(self, result: PreResult) -> Prompt:
    """Constructs initial prompt (with proj code) of crash analyzer agent."""
    default_prompt_builder = prompt_builder.DefaultTemplateBuilder(
        model=self.llm,
        ben_name=self.ben_name,
        trial=self.trial,
        benchmark=result.benchmark)
    # Trimmed fuzz target code and proj code.
    trimmed_code = (result.slice_ast_code or result.del_comment_code or
                    result.ori_code)
    if result.selected_label == 'ben':
      crash_info = result.benchmark.crash_info
    else:  # 'new'
      crash_info = result.run_result.crash_info
    prompt = default_prompt_builder.build_ana_code_prompt(
        trimmed_code, crash_info)

    return prompt

  def _handle_conclusion(self, cur_round: int, response: str,
                         ana_result: AnaResult):
    """Parses LLM conclusion, analysis and suggestion."""
    logger.info('----- ROUND %02d Received conclusion -----',
                cur_round,
                ben_name=self.ben_name,
                trial=self.trial)

    conclusion = self._parse_tag(response, 'conclusion')
    if conclusion == 'TARGET_BUG':
      ana_result.true_bug = False
    elif conclusion == 'PROJECT_BUG':
      ana_result.true_bug = True
    else:
      logger.error('***** Failed to match conclusion in %02d rounds *****',
                   cur_round,
                   ben_name=self.ben_name,
                   trial=self.trial)

    ana_result.reasoning = self._parse_tag(response, 'reasoning')
    if not ana_result.reasoning:
      logger.error('Round %02d No reasoning in conclusion: %s',
                   cur_round,
                   response,
                   ben_name=self.ben_name,
                   trial=self.trial)

    ana_result.analysis_and_suggestion = \
      self._parse_tag(response, 'analysis_and_suggestion')
    if not ana_result.analysis_and_suggestion:
      logger.error('Round %02d No analysis and suggestion in conclusion: %s',
                   cur_round,
                   response,
                   ben_name=self.ben_name,
                   trial=self.trial)

    ana_result.ana = ana_result.true_bug is not None and \
      ana_result.reasoning.strip() != '' and \
        ana_result.analysis_and_suggestion.strip() != ''

  def _format_gdb_execution_result(self, gdb_command: str,
                                   process: sp.CompletedProcess) -> str:
    return (f'<gdb_command>\n{gdb_command.strip()}\n</gdb_command>\n'
            f'<gdb_output>\n{process.stdout}\n</gdb_output>\n'
            f'<stderr>\n{process.stderr}\n</stderr>\n')

  def _handle_gdb_command(self, cur_round: int, response: str, tool: GDBTool,
                          prompt: Prompt) -> Prompt:
    """Handles the command from LLM with GDB tool."""
    prompt_text = ''
    command = self._parse_tag(response, 'gdb')
    if command:
      process = tool.execute_in_screen(command)
      prompt_text += self._format_gdb_execution_result(command, process)
      # TODO(maoyi): maybe simplify as add_problem?
      prompt.append(prompt_text)
    else:
      logger.warning('ROUND %02d No GDB command from LLM response: %s',
                     cur_round,
                     response,
                     ben_name=self.ben_name,
                     trial=self.trial)
      prompt_text += ('No gdb command received, Please follow the '
                      'interaction protocols:\n'
                      f'{tool.tutorial()}')
      # TODO(maoyi): maybe simplify as add_problem?
      prompt.append(prompt_text)
    return prompt

  def _gdb_tool_reaction(self, cur_round: int, response: str,
                         ana_result: AnaResult) -> Optional[Prompt]:
    """Saves LLM conclusion or executes its command."""
    if self._parse_tag(response, 'conclusion'):
      return self._handle_conclusion(cur_round, response, ana_result)
    prompt = prompt_builder.DefaultTemplateBuilder(model=self.llm,
                                                   ben_name=self.ben_name,
                                                   trial=self.trial).build()
    return self._handle_gdb_command(cur_round, response, self.analyze_tool,
                                    prompt)

  def _parse_csa_logs(self, file_path: str, ben_name: str,
                      trial: int) -> List[CSABug]:
    """Parses Clang static analysis logs (error *or* warning)."""
    if not os.path.isfile(file_path):
      logger.error("File %s does not exist or is not accessible.",
                   file_path,
                   ben_name=ben_name,
                   trial=trial)
      return []

    bugs: list[CSABug] = []
    try:
      with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

      i = 0
      while i < len(lines):
        m = ERROR_LINE_RE.match(lines[i])
        if not m:
          i += 1
          continue

        # groups: 1-path, 2-line, 3-col, 4-severity, 5-msg, 6-checker_id
        file_path = m.group(1).strip()
        line_num = int(m.group(2))
        col_num = int(m.group(3))
        severity = m.group(4)
        msg = m.group(5).strip()
        checker_id = m.group(6).strip()

        code_line = ""
        j = i + 1
        while j < len(lines):
          code_match = re.match(r'\s*\d+\s+\|\s(.*)', lines[j])
          if code_match:
            code_line = code_match.group(1).rstrip()
            break
          j += 1

        bugs.append(
            CSABug(
                file_path=file_path,
                line=line_num,
                column=col_num,
                severity=severity,
                msg=msg,
                checker_id=checker_id,
                code=code_line,
            ))
        i = j + 2  # Skip “^~~~~”
      return bugs

    except Exception as e:
      logger.error("Failed to parse CSA logs: %s",
                   e,
                   ben_name=ben_name,
                   trial=trial)
      return []

  def _normalize_path(self, path: str) -> str:
    """Remove ../ etc. and unify the real path on disk;
    does not require the file to exist."""
    # Convert /a/../b to /b
    path = os.path.normpath(path)
    # Take the part after '/src/...'
    idx = path.find('/src/')
    return path[idx:] if idx != -1 else path

  def _same_source_file(self, a: str, b: str) -> bool:
    """Determine whether two paths can be considered the same
    source file (ignoring .c/.cc differences)."""
    a_norm = self._normalize_path(a)
    b_norm = self._normalize_path(b)
    if a_norm == b_norm:
      return True
    # Ignore the suffix and compare
    a_base = os.path.splitext(a_norm)[0]
    b_base = os.path.splitext(b_norm)[0]
    return a_base == b_base

  def _extract_matched_csa_bug(
      self,
      crash_stack: Optional[List[List[str]]],
      csa_bugs: List[CSABug],
  ) -> Optional[CSABug]:
    """Checks if line LLVMFuzzerTestOneInput in crash stack
    matches any CSA bugs."""
    if not crash_stack:
      logger.warning("No crash stack available",
                     ben_name=self.ben_name,
                     trial=self.trial)
      return None

    for stack in crash_stack:
      for frame in stack:
        m = CSA_FRAME_PATTERN.search(frame)
        if not m:
          continue
        crash_path, crash_line = m.group(1), int(m.group(2))
        for bug in csa_bugs:
          if (bug.line == crash_line and
              self._same_source_file(bug.file_path, crash_path)):
            return bug
    return None

  def _has_csa_bug(self, log_path: str | Path) -> bool:
    """Returns True iff scan-build log reports at least one bug.
    Example line matched: scan-build: 2 bugs found."""
    log_path = Path(log_path)
    if not log_path.is_file():
      raise FileNotFoundError(log_path)

    with log_path.open("r", encoding="utf-8", errors="ignore") as fp:
      for line in fp:
        m = BUGS_FOUND_RE.search(line)
        if m and int(m.group(1)) > 0:
          return True
    return False

  def _analyze_weighted_heuristic_similarity(self, log_path: str,
                                             pre_result: PreResult,
                                             ana_result: AnaResult):
    """Analyzes the similarity and returns the score."""
    # TODO(maoyi): add more heuristics for enter proj case
    # For not enter proj case, that is, pre_judge is False bug, \
    # score increases by 0.5.
    score = 0.0
    if pre_result.pre_judge is False:
      score += 0.5
    crash_stack = pre_result.run_result.crash_stack
    csa_bugs = self._parse_csa_logs(log_path, self.ben_name, self.trial)
    logger.info('csa_bugs: %s',
                csa_bugs,
                ben_name=self.ben_name,
                trial=self.trial)
    # If reproduced crash stack matches with csa bugs, \
    # score increases by 0.4.

    matched_csa_bug = self._extract_matched_csa_bug(crash_stack, csa_bugs)
    logger.info('matched_csa_bug: %s',
                matched_csa_bug,
                ben_name=self.ben_name,
                trial=self.trial)
    if matched_csa_bug:
      score += 0.4
      ana_result.filtered_csa_info = str(matched_csa_bug)
    ana_result.csa_score = score
    # If final score is greater than 0.8, \
    # we consider it a False bug, and the analysis is successful.
    if score > 0.8:
      ana_result.true_bug = False
      ana_result.ana = True

  def execute(self, result_history: list[Result]) -> Result:
    """Executes the agent based on PreResult."""
    logger.info('Executing Crash Analyzer',
                ben_name=self.ben_name,
                trial=self.trial)
    last_result = result_history[-1]

    if isinstance(last_result, PreResult):
      self.analyze_tool = GDBTool(last_result.benchmark,
                                  last_result.trial,
                                  tool_name='gdb',
                                  pre_result=last_result)
      ana_result = AnaResult(benchmark=last_result.benchmark,
                             trial=self.trial,
                             work_dirs=last_result.work_dirs,
                             author=last_result.author,
                             chat_history={self.name: []})

      #TODO(maoyi): Optimize the nested if-else logic
      # Clang Static Analyzer(CSA)
      # CSA Compile
      csa_compile_proc = self.analyze_tool.execute_csa_compile()

      csa_compile_log_path = last_result.work_dirs.csa_compile_logs_target(
          last_result.trial)
      with open(csa_compile_log_path, 'a+') as compile_log_file:
        compile_log_file.write(csa_compile_proc.stdout)
        compile_log_file.write(csa_compile_proc.stderr)

      if csa_compile_proc.returncode == 0:
        logger.info('Clang static analysis plugin compile success',
                    ben_name=self.ben_name,
                    trial=self.trial)
        # CSA Scan
        csa_scan_proc = self.analyze_tool.execute_csa_scan()

        csa_scan_log_path = last_result.work_dirs.csa_scan_logs_target(
            last_result.trial)
        with open(csa_scan_log_path, 'a+') as scan_log_file:
          scan_log_file.write(csa_scan_proc.stdout)
          scan_log_file.write(csa_scan_proc.stderr)

        if csa_scan_proc.returncode == 0:
          logger.info('Clang static analysis scan success',
                      ben_name=self.ben_name,
                      trial=self.trial)
          has_bug = self._has_csa_bug(csa_scan_log_path)
          if has_bug:
            logger.info('Clang static analysis reported bugs',
                        ben_name=self.ben_name,
                        trial=self.trial)
            with open(csa_scan_log_path, 'r', encoding='utf-8',
                      errors='ignore') as f:
              csa_info = f.read()
            self.analyze_tool.csa_info = csa_info
            ana_result.csa_info = csa_info
            self._analyze_weighted_heuristic_similarity(csa_scan_log_path,
                                                        last_result, ana_result)
          else:
            logger.info('No bugs found in clang static analysis',
                        ben_name=self.ben_name,
                        trial=self.trial)
        else:
          logger.error(
              'Clang static analysis scan failed with '
              'return code %d: %s',
              csa_compile_proc.returncode,
              csa_compile_proc.stderr,
              ben_name=self.ben_name,
              trial=self.trial)
      else:
        logger.error(
            'Clang static analysis plugin compile failed with '
            'return code %d: %s',
            csa_compile_proc.returncode,
            csa_compile_proc.stderr,
            ben_name=self.ben_name,
            trial=self.trial)

      if ana_result.csa_score > 0.8:
        logger.info('CrashAnalyzer csa score: %.2f(> 0.8), skips rest steps.',
                    ana_result.csa_score,
                    ben_name=self.ben_name,
                    trial=self.trial)
        return ana_result

      # Launch GDB and load fuzz target binary
      self.analyze_tool.execute(
          f'screen -dmS gdb_session -L '
          f'-Logfile /tmp/gdb_log.txt '
          f'gdb /out/{last_result.benchmark.of_target_name}')

      if last_result.slice_ast_code or \
        last_result.del_comment_code or last_result.ori_code:
        prompt = self._initial_code_prompt(last_result)
      else:
        prompt = self._initial_prompt(last_result)
      prompt.add_problem(self.analyze_tool.tutorial())
      prompt.save(last_result.work_dirs.ana_prompt_target(self.trial))

      cur_round = 1
      try:
        client = self.llm.get_chat_client(model=self.llm.get_model())
        while prompt and cur_round < MAX_ROUND:
          ana_result.chat_history[self.name].append(prompt.get())
          logger.info('CrashAnalyzer ROUND %02d agent prompt: %s',
                      cur_round,
                      prompt.get(),
                      ben_name=self.ben_name,
                      trial=self.trial)
          # Currently only support maintaining GPT and Gemini chat window
          response = self.llm.chat_llm(client=client, prompt=prompt)
          ana_result.chat_history[self.name].append(response)
          logger.debug('CrashAnalyzer ROUND %02d LLM response: %s',
                       cur_round,
                       response,
                       ben_name=self.ben_name,
                       trial=self.trial)
          # Each prompt is new
          prompt = self._gdb_tool_reaction(cur_round, response, ana_result)
          cur_round += 1
          self._sleep_random_duration()
      except Exception as e:
        logger.debug('Caught error: %s',
                     e,
                     ben_name=self.ben_name,
                     trial=self.trial)

      return ana_result

    logger.error("Expected a PreResult object in results list",
                 ben_name=self.ben_name,
                 trial=self.trial)
    ana_result = AnaResult(benchmark=last_result.benchmark,
                           trial=self.trial,
                           work_dirs=last_result.work_dirs,
                           author=last_result.author)
    return ana_result
