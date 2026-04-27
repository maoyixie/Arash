"""A tool for LLM agents to interact within a GDB."""

import subprocess as sp
import time

import logger
from experiment.benchmark import Benchmark
from results import PreResult
from tool.base_tool import BaseTool


class GDBTool(BaseTool):
  """A tool for LLM agents to interact within a GDB."""

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               tool_name: str,
               pre_result: PreResult,
               csa_info: str = '') -> None:
    super().__init__(benchmark, trial, tool_name)
    self.pre_result = pre_result
    self.csa_info = csa_info
    self.mod_ben_name = pre_result.env_info.mod_ben_name
    self.image_name = pre_result.env_info.image_name
    self.container_id = pre_result.env_info.container_id

  def tutorial(self) -> str:
    """Constructs a tool guide tutorial for LLM agents."""
    return self._get_tutorial_file_content('gdb_tool.txt').replace(
        '{OF_TARGET_NAME}', self.benchmark.of_target_name)

  def _execute_command(self,
                       command: list[str],
                       in_container: bool = False) -> sp.CompletedProcess:
    """Executes the |command| in subprocess and log output."""
    result = sp.run(command,
                    stdout=sp.PIPE,
                    stderr=sp.PIPE,
                    check=False,
                    text=True,
                    errors='replace')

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

  def execute_in_screen(self, gdb_command: str) -> sp.CompletedProcess:
    """Sends a command to the gdb_session screen and returns GDB output."""
    self.execute('screen -S gdb_session -X logfile flush 0')
    self.execute('truncate -s 0 /tmp/gdb_log.txt')

    safe_cmd = gdb_command.replace('"', '\\"') + '\r'
    self.execute(f'screen -S gdb_session -X stuff "{safe_cmd}"')

    time.sleep(1.0)
    self.execute('screen -S gdb_session -X logfile flush 0')
    return self.execute('cat /tmp/gdb_log.txt')

  def execute_csa_compile(self) -> sp.CompletedProcess:
    """Executes the clang static analysis compile command and returns output."""
    # Compile CSA plugin, use apt installed version
    csa_compile_command = (
        'clang++-apt -std=c++20 -fPIC -shared /csa/*.cpp '
        '-I/usr/lib/llvm-18/include '
        '-L/usr/lib/llvm-18/lib '
        '/usr/lib/llvm-18/lib/libclangStaticAnalyzerCore.a '
        '/usr/lib/llvm-18/lib/libclangStaticAnalyzerCheckers.a '
        '/usr/lib/llvm-18/lib/libclangStaticAnalyzerFrontend.a '
        '-lclang-cpp '
        '-Wl,-rpath,/usr/lib/llvm-18/lib '
        '-o /csa/libCSACheckers.so')
    return self.execute(csa_compile_command)

  def execute_csa_scan(self) -> sp.CompletedProcess:
    """Executes the clang static analysis scan command and returns output."""
    # Choose compiler, use apt installed version
    if self.benchmark.of_target_path.endswith('.cc'):
      compiler = 'clang++-apt'
    else:  # Assume endswith .c
      compiler = 'clang-apt'

    # Concatenate header path
    extra_compile_flag = ''
    if self.benchmark.extra_compile_flag:
      extra_compile_flag = ' '.join(
          f'{flag}' for flag in self.benchmark.extra_compile_flag)
    header_path = ''
    if self.benchmark.header_path:
      header_path = ' '.join(f'-I{path}' for path in self.benchmark.header_path)

    # Load CSA plugin and scan, use apt installed version
    # Add checker here
    csa_scan_command = (
        f'scan-build-18 --use-analyzer=/usr/local/bin/{compiler} '
        '-load-plugin /csa/libCSACheckers.so '
        '-enable-checker fuzzer.MemcpySrcOverread '
        '-enable-checker fuzzer.MkdtempConstArg '
        '-enable-checker fuzzer.FreeConstPointer '
        '-enable-checker fuzzer.InputOverread '
        '-enable-checker fuzzer.StrndupWrite '
        '-enable-checker fuzzer.VaListUninit '
        '-enable-checker fuzzer.SizeBoundLoad '
        '-enable-checker fuzzer.FreeMisuse '
        f'{compiler} {extra_compile_flag} '
        f'-c {self.benchmark.of_target_path} {header_path}')
    return self.execute(csa_scan_command)

  def terminate(self) -> bool:
    """Terminates the container."""
    terminate_container_command = ['docker', 'stop', self.container_id]
    result = self._execute_command(terminate_container_command)
    return result.returncode == 0
