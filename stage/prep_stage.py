"""The Prep Stage class for setting up an environment and reproducing
the crash."""

import os
import re
import shutil
from typing import Optional, Tuple

import logger
import tool.container_tool
from experiment import builder_runner
from experiment.builder_runner import BuildResult, EnvInfo, Stack, Stacks
from results import PreResult, Result
from stage.base_stage import BaseStage
from tool.container_tool import ProjectContainerTool


class PrepareStage(BaseStage):
  """Prepares an environment and reproduces the crash. The environment
  would be used in the following analysis stage and repair stage."""

  def _rectify_docker_tag(self, docker_tag: str) -> str:
    """Rectifies the docker tag."""
    # Replace "::" and any character not \w, _, or . with "-".
    valid_docker_tag = re.sub(r'::', '-', docker_tag)
    valid_docker_tag = re.sub(r'[^\w_.]', '-', valid_docker_tag)
    # Docker fails with tags containing -_ or _-.
    valid_docker_tag = re.sub(r'[-_]{2,}', '-', valid_docker_tag)
    return valid_docker_tag

  def _nonzero_line_count(self, stack: Stack) -> int:
    """Counts the number of frames in the stack whose line number is not 0."""
    return sum(1 for _, _, line, _ in stack if line != 0)

  def select_richer_first_stack(
      self,
      new_stacks: Stacks,
      ben_stacks: Stacks,
  ) -> Tuple[Optional[Stacks], str]:
    """Compares new_stacks[0] and ben_stacks[0] for the number of frames
    with "line number ≠ 0".
    - Return the corresponding stack (Stacks) if there are more
    - If the number is equal:
      * If both are 0, return None
      * Otherwise return new_stacks by default"""
    new_first: Stack = new_stacks[0] if new_stacks else []
    ben_first: Stack = ben_stacks[0] if ben_stacks else []

    new_cnt = self._nonzero_line_count(new_first)
    ben_cnt = self._nonzero_line_count(ben_first)

    if new_cnt > ben_cnt:
      return new_stacks, 'new'
    if ben_cnt > new_cnt:
      return ben_stacks, 'ben'
    # Equal
    # There are no valid line numbers on either side
    if new_cnt == 0:
      return None, 'ben'
    return new_stacks, 'new'

  def execute(self, result_history: list[Result]) -> Result:
    """Executes the preparation stage."""
    last_result = result_history[-1]
    logger.debug('Preparation Stage Starts',
                 ben_name=self.ben_name,
                 trial=last_result.trial)

    if not isinstance(last_result, Result):
      logger.error('Init must be a Result',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      raise TypeError

    # Multiple thread share one oss fuzz project folder.
    generated_oss_fuzz_project = self._rectify_docker_tag(
        f'{last_result.benchmark.ben_name}-trial{last_result.trial}')
    build_log_path = last_result.work_dirs.prep_build_logs_target(
        last_result.trial)
    self.prep_tool = ProjectContainerTool(
        last_result.benchmark,
        last_result.trial,
        tool_name='reproduce',
        mod_ben_name=generated_oss_fuzz_project,
        build_log_path=build_log_path)
    env_info = EnvInfo(mod_ben_name=generated_oss_fuzz_project,
                       image_name=self.prep_tool.image_name,
                       container_id=self.prep_tool.container_id)

    if not self.prep_tool.image_name or not self.prep_tool.container_id:
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       env_info=env_info)

    # Compile.
    logger.info('Compiling the fuzz target',
                ben_name=self.ben_name,
                trial=self.trial)
    build_process = self.prep_tool.execute('compile')

    with open(build_log_path, 'a+') as log_file:
      log_file.write(build_process.stdout)
      log_file.write(build_process.stderr)

    # Check whether binary exists.
    check_process = self.prep_tool.execute(
        f'ls /out/{last_result.benchmark.of_target_name}')

    # Copy err.log into work dir.
    try:
      shutil.copyfile(
          os.path.join(
              tool.container_tool.get_build_artifact_dir(
                  generated_oss_fuzz_project, "workspace"), 'err.log'),
          last_result.work_dirs.prep_error_logs_target(last_result.trial))
    except FileNotFoundError as e:
      logger.error('Cannot get err.log for %s: %s',
                   generated_oss_fuzz_project,
                   e,
                   ben_name=self.ben_name,
                   trial=last_result.trial)

    build_result = BuildResult(compile_succeed=build_process.returncode == 0,
                               binary_exist=check_process.returncode == 0,
                               returncode=build_process.returncode,
                               stdout=build_process.stdout,
                               stderr=build_process.stderr)
    if not (build_result.compile_succeed and build_result.binary_exist):
      logger.error('Failed to build the project',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       env_info=env_info)

    self.prep_tool.run_log_path = last_result.work_dirs.prep_run_logs_target(
        last_result.trial)
    run_result = self.prep_tool.reproduce_crash(
        self.prep_tool.benchmark.of_target_name)

    if not (run_result.new_target_stacks and run_result.ben_target_stacks):
      logger.error('Missed (new/ben) target stacks for code extraction',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       run_result=run_result,
                       env_info=env_info,
                       prep=run_result.match,
                       pre_judge=run_result.pre_judge)

    self.prep_tool.ori_code_path = last_result.work_dirs.ori_code_logs_target(
        last_result.trial)
    processed_new_target_stacks = \
      builder_runner.normalize_and_filter_target_stacks(
        run_result.new_target_stacks,
        last_result.benchmark.proj_folder_name_in_docker)
    processed_ben_target_stacks = \
      builder_runner.normalize_and_filter_target_stacks(
        run_result.ben_target_stacks,
        last_result.benchmark.proj_folder_name_in_docker)
    # selected_label: crash info
    selected_target_stacks, selected_label = self.select_richer_first_stack(
        processed_new_target_stacks, processed_ben_target_stacks)

    # selected_label is 'ben'(default)
    if not selected_target_stacks:
      logger.error('No valid stacks found for code extraction',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       run_result=run_result,
                       env_info=env_info,
                       prep=run_result.match,
                       pre_judge=run_result.pre_judge)

    # Only extract code in the first stack
    #TODO(maoyi): maybe we need to extract code in other stacks
    extract_result = self.prep_tool.extract_code_in_first_stack(
        selected_target_stacks)

    if not extract_result:
      logger.error(
          'Some failures occurred during code extraction in the first stack',
          ben_name=self.ben_name,
          trial=last_result.trial)
      # Not proj code
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       run_result=run_result,
                       env_info=env_info,
                       prep=run_result.match,
                       pre_judge=run_result.pre_judge,
                       selected_label=selected_label,
                       selected_target_stacks=selected_target_stacks)

    with open(self.prep_tool.ori_code_path,
              'r',
              encoding='utf-8',
              errors='ignore') as f:
      ori_code = f.read()
    self.prep_tool.del_comment_code_path = \
      last_result.work_dirs.del_comment_logs_target(last_result.trial)
    strip_result = self.prep_tool.strip_code()

    if not strip_result:
      # With proj code
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       run_result=run_result,
                       env_info=env_info,
                       prep=run_result.match,
                       pre_judge=run_result.pre_judge,
                       selected_label=selected_label,
                       selected_target_stacks=selected_target_stacks,
                       ori_code=ori_code)

    with open(self.prep_tool.del_comment_code_path,
              'r',
              encoding='utf-8',
              errors='ignore') as f:
      del_comment_code = f.read()
    self.prep_tool.slice_ast_code_path = \
      last_result.work_dirs.slice_logs_target(last_result.trial)
    # NOTE: `slice_ast()` performs a lightweight reverse slice:
    # - Primary: reverse data dependencies via assignments/declarations
    # - Minimal control dependencies: keep nearest enclosing control headers
    #   (if/for/while/switch/do-while) and include condition identifiers as
    #   additional dependencies.
    # Pointer aliasing is still approximated (known limitation), but we apply
    # a small heuristic to reduce misses: treat assignments as relevant when
    # identifiers appearing in the LHS (e.g., *p, p->f, buf[i]) intersect the
    # dependency set.
    slice_result = self.prep_tool.slice_ast()

    if not slice_result:
      # With proj code deleting comment
      return PreResult(benchmark=last_result.benchmark,
                       trial=last_result.trial,
                       work_dirs=last_result.work_dirs,
                       author=last_result.author,
                       build_result=build_result,
                       run_result=run_result,
                       env_info=env_info,
                       prep=run_result.match,
                       pre_judge=run_result.pre_judge,
                       selected_label=selected_label,
                       selected_target_stacks=selected_target_stacks,
                       ori_code=ori_code,
                       del_comment_code=del_comment_code)

    with open(self.prep_tool.slice_ast_code_path,
              'r',
              encoding='utf-8',
              errors='ignore') as f:
      slice_ast_code = f.read()

    # With proj code slicing AST
    return PreResult(benchmark=last_result.benchmark,
                     trial=last_result.trial,
                     work_dirs=last_result.work_dirs,
                     author=last_result.author,
                     build_result=build_result,
                     run_result=run_result,
                     env_info=env_info,
                     prep=run_result.match,
                     pre_judge=run_result.pre_judge,
                     selected_label=selected_label,
                     selected_target_stacks=selected_target_stacks,
                     ori_code=ori_code,
                     del_comment_code=del_comment_code,
                     slice_ast_code=slice_ast_code)
