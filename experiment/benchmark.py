"""Benchmark class that contains the crash related information."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any, Optional

import yaml

from experiment import builder_runner

logger = logging.getLogger(__name__)

FUZZ_TARGET = {'fuzz_target.c', 'fuzz_target.cc'}
REQUIRED_FILES = {'run.log', 'project.yaml', 'testcase'}


def quoted_string_presenter(dumper, data):
  """A custom representer for quoting strings."""
  if '\n' in data:
    return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='|')
  return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='"')


class Benchmark:
  """Represents a benchmark."""

  def __init__(self,
               benchmark_dir: str,
               csa_dir: str,
               project: str = '',
               proj_folder_name_in_docker: str = '',
               language: str = '',
               sanitizer: str = '',
               commit: str = '',
               of_target_name: str = '',
               of_target_path: str = '',
               target_path: str = '',
               target_code: str = '',
               testcase_path: str = '',
               symptom: str = '',
               crash_info: str = '',
               extra_compile_flag: Optional[list[str]] = None,
               index: int = 0,
               header_path: Optional[list[str]] = None,
               crash_stack: Optional[list[list[str]]] = None,
               crash_func: Optional[dict] = None):
    self.benchmark_dir = benchmark_dir  # benchmark directory path
    self.csa_dir = csa_dir  # Clang Static Analysis rules directory
    self.ben_name = os.path.basename(benchmark_dir)  # benchmark folder name
    self.project = project
    self.proj_folder_name_in_docker = proj_folder_name_in_docker
    self.language = language
    self.sanitizer = sanitizer
    self.commit = commit
    self.of_target_name = of_target_name  # OSS-Fuzz target name
    self.of_target_path = of_target_path  # OSS-Fuzz target path
    self.target_path = target_path
    self.target_code = target_code
    self.testcase_path = testcase_path
    self.symptom = symptom
    self.crash_info = crash_info
    self.extra_compile_flag = extra_compile_flag
    self.index = index  # exp index
    self.header_path = header_path
    self.crash_stack = crash_stack if crash_stack else []
    self.crash_func = crash_func if crash_func else {}

  def __str__(self) -> str:
    return (f'Benchmark<ben_name={self.ben_name}, project={self.project}, '
            f'language={self.language}, '
            f'sanitizer={self.sanitizer}, '
            f'commit={self.commit}, '
            f'target_path={self.target_path}, '
            f'testcase_path={self.testcase_path}, '
            f'symptom={self.symptom}>')

  def __repr__(self) -> str:
    return (f'Benchmark<ben_name={self.ben_name}, project={self.project}, '
            f'language={self.language}, '
            f'sanitizer={self.sanitizer}, '
            f'commit={self.commit}, '
            f'target_path={self.target_path}, '
            f'testcase_path={self.testcase_path}, '
            f'symptom={self.symptom}>')

  def is_valid_benchmark_dir(self) -> bool:
    """Checks if |benchmark_dir| is a valid benchmark directory."""
    files = {
        f: os.path.join(self.benchmark_dir, f)
        for f in os.listdir(self.benchmark_dir)
        if os.path.isfile(os.path.join(self.benchmark_dir, f))
    }
    logger.info('Directory(%s) includes: %s', self.benchmark_dir,
                list(files.keys()))

    if len(files) != 4:
      logger.error(
          'Directory(%s) does not include exactly 4 files. Found %s files.',
          self.benchmark_dir, len(files))
      return False

    file_set = set(files)
    missing_files = REQUIRED_FILES - file_set
    if missing_files:
      logger.error('Directory(%s) is missing required files: %s',
                   self.benchmark_dir, missing_files)
      return False

    extra_file = file_set - REQUIRED_FILES
    target_file = next((f for f in extra_file if f in FUZZ_TARGET), None)
    if not target_file:
      logger.error(
          'Directory(%s) does not include fuzz_target file with accepted \
            extension (.c, .cc)', self.benchmark_dir)
      return False

    empty_files = [f for f, path in files.items() if os.path.getsize(path) == 0]
    if empty_files:
      logger.warning('Directory(%s) contains empty file(s): %s',
                     self.benchmark_dir, empty_files)

    return True

  def parse_project_yaml(self) -> bool:
    """Parses project yaml file."""
    file_path = os.path.join(self.benchmark_dir, 'project.yaml')
    if not os.path.exists(file_path):
      logger.error('project.yaml does not exist in directory(%s)',
                   self.benchmark_dir)
      return False

    with open(file_path, 'r') as f:
      data = yaml.safe_load(f)

    self.project = str(data.get('project', '') or '')
    self.proj_folder_name_in_docker = str(
        data.get('proj_folder_name_in_docker', '') or '')
    self.language = str(data.get('language', '') or '')
    self.sanitizer = str(data.get('sanitizer', '') or '')
    self.commit = str(data.get('commit', '') or '')
    self.of_target_name = str(data.get('of_target_name', '') or '')
    self.of_target_path = str(data.get('of_target_path', '') or '')
    self.extra_compile_flag = data.get('extra_compile_flag', [])
    self.index = int(data.get('index', 0))
    self.header_path = data.get('header_path', [])

    if not self.project:
      logger.error("Missing 'project' field in %s", file_path)
      return False

    if not self.proj_folder_name_in_docker:
      logger.warning(
          "Missing 'proj_folder_name_in_docker' field in %s, " \
          "use project name instead.",
          file_path)
      self.proj_folder_name_in_docker = self.project

    if not self.language:
      logger.error("Missing 'language' field in %s", file_path)
      return False

    if not self.sanitizer:
      logger.error("Missing 'sanitizer' field in %s", file_path)
      return False

    if not self.commit:
      logger.warning(
          "Missing 'commit' field in %s. May not be able to reproduce crash",
          file_path)

    if not self.of_target_name:
      logger.error("Missing 'of_target_name' field in %s", file_path)
      return False

    if not self.of_target_path:
      logger.error("Missing 'of_target_path' field in %s", file_path)
      return False

    if not self.index:
      logger.warning("Missing 'index' field in %s. Not using index", file_path)

    return True

  # Must validate before calling this method.
  def parse_benchmark_files(self) -> bool:
    """Parses validated benchmark files."""
    if not self.parse_project_yaml():
      logger.error('Failed to parse project.yaml in %s', self.benchmark_dir)
      return False

    files = {
        f: os.path.join(self.benchmark_dir, f)
        for f in os.listdir(self.benchmark_dir)
        if os.path.isfile(os.path.join(self.benchmark_dir, f)) and
        f != 'project.yaml'
    }

    for f, file_path in files.items():
      if f == 'testcase':
        try:
          setattr(self, 'testcase_path', file_path)
        except Exception as e:
          logger.error('Failed to set testcase: %s in benchmark: %s, %s',
                       file_path, self.ben_name, e)
          return False
      elif f in FUZZ_TARGET:
        try:
          setattr(self, 'target_path', file_path)
          setattr(self, 'target_code', open(file_path, 'r').read())
        except Exception as e:
          logger.error('Failed to set fuzz_target: %s in benchmark: %s, %s',
                       file_path, self.ben_name, e)
          return False
      elif f == 'run.log':
        try:
          parse_result = builder_runner.parse_libfuzzer_logs(
              file_path,
              self.proj_folder_name_in_docker,
              ben_name=self.ben_name,
              trial=0)
          logger.info('parse_result: %s', parse_result)

          if not parse_result.symptom:
            logger.error('Missing symptom in parsed libFuzzer logs: %s',
                         file_path)
            return False
          if not parse_result.crash_info:
            logger.error('Missing crash_info in parsed libFuzzer logs: %s',
                         file_path)
            return False
          if not parse_result.crash_stack:
            logger.error('Missing crash_stack in parsed libFuzzer logs: %s',
                         file_path)
            return False
          if not parse_result.crash_func:
            logger.warning('Missing crash_func in parsed libFuzzer logs: %s',
                           file_path)

          setattr(self, 'symptom', parse_result.symptom)
          setattr(self, 'crash_info', parse_result.crash_info)
          setattr(self, 'crash_stack', parse_result.crash_stack)
          setattr(self, 'crash_func', parse_result.crash_func)
        except Exception as e:
          logger.error(
              'Failed to process libFuzzer logs: %s in benchmark: %s, %s',
              file_path, self.ben_name, e)
          return False
      else:
        logger.error('Unsupported file name: %s', f)
        return False

    return True

  @classmethod
  def to_yaml(cls,
              benchmarks: list[Benchmark],
              outdir: str = './',
              out_basename: str = ''):
    """Converts and saves selected fields of a benchmark to a YAML file."""
    # Register the custom representer
    yaml.add_representer(str, quoted_string_presenter)
    result: dict[str, Any] = {
        'benchmark_dir': benchmarks[0].benchmark_dir,
        'csa_dir': benchmarks[0].csa_dir,
        'ben_name': benchmarks[0].ben_name,
        'project': benchmarks[0].project,
        'language': benchmarks[0].language,
        'target_path': benchmarks[0].target_path,
        'testcase_path': benchmarks[0].testcase_path,
        'symptom': benchmarks[0].symptom,
        'crash_info': benchmarks[0].crash_info,
        'target_code': benchmarks[0].target_code,
    }

    if not out_basename:
      out_basename = f'{benchmarks[0].ben_name}.yaml'
    with open(os.path.join(outdir, out_basename), 'w') as file:
      yaml.dump(result, file, default_flow_style=False, width=sys.maxsize)
