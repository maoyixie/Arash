"""A tool to validate the fixed fuzz target by means of execution."""

import subprocess as sp

import logger
from experiment import builder_runner, oss_fuzz_checkout
from experiment.benchmark import Benchmark
from experiment.builder_runner import RunResult
from results import AnaResult, PreResult
from tool.base_tool import BaseTool


class ValidateTool(BaseTool):
  """A tool to validate the fixed fuzz target by means of execution."""

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               tool_name: str,
               pre_result: PreResult,
               ana_result: AnaResult,
               build_log_path: str = '',
               run_log_path: str = '') -> None:
    super().__init__(benchmark, trial, tool_name)
    self.pre_result = pre_result
    self.ana_result = ana_result
    self.mod_ben_name = pre_result.env_info.mod_ben_name
    self.image_name = pre_result.env_info.image_name
    self.container_id = pre_result.env_info.container_id
    self.build_log_path = build_log_path
    self.run_log_path = run_log_path

  def tutorial(self) -> str:
    """Constructs a tool guide tutorial for LLM agents."""
    return ''

  def execute_new_fuzz_target(self) -> RunResult:
    """Executes new fuzz target with original testcase in the container
    and verifies whether it causes crash."""
    execute_command = [
        'docker', 'exec', self.container_id, '/bin/bash', '-c',
        f'/out/{self.benchmark.of_target_name} /artifact/testcase'
    ]

    result = sp.run(execute_command,
                    cwd=oss_fuzz_checkout.OSS_FUZZ_DIR,
                    stdin=sp.DEVNULL,
                    stdout=sp.PIPE,
                    stderr=sp.PIPE,
                    check=False,
                    text=True)
    with open(self.run_log_path, 'a+') as log_file:
      log_file.write(result.stdout)
      log_file.write(result.stderr)

    if result.returncode == 0:
      logger.info('Repair succeed! New fuzz target did not trigger crash in %s',
                  self.mod_ben_name,
                  ben_name=self.benchmark.ben_name,
                  trial=self.trial)

      return RunResult(stdout=result.stdout, stderr=result.stderr)

    # TODO(maoyi): handle emtpy situation
    # Seems symptom is always empty.
    symptom, crash_info, crash_stack, crash_func = \
      builder_runner.parse_libfuzzer_logs(
        self.run_log_path, self.benchmark.project,
        ben_name=self.benchmark.ben_name, trial=self.trial)
    logger.info('Repair failed! New fuzz target triggered crash in %s\n' \
                'Crash info:\n%s',
                self.mod_ben_name,
                crash_info,
                ben_name=self.benchmark.ben_name,
                trial=self.trial)

    return RunResult(crash=True,
                     returncode=result.returncode,
                     stdout=result.stdout,
                     stderr=result.stderr,
                     symptom=symptom,
                     crash_info=crash_info,
                     crash_stack=crash_stack,
                     crash_func=crash_func)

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

  def terminate(self) -> bool:
    """Terminates the container."""
    terminate_container_command = ['docker', 'stop', self.container_id]
    result = self._execute_command(terminate_container_command)
    return result.returncode == 0
