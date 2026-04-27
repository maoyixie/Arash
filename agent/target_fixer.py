"""An LLM agent to fix the fuzz target."""

import os
import shutil
import time
from datetime import timedelta
from typing import Optional

import logger
import tool.container_tool
from agent.base_agent import BaseAgent
from experiment.builder_runner import BuildResult
from llm_toolkit import prompt_builder
from llm_toolkit.prompts import Prompt
from results import AnaResult, FixResult, PreResult, Result
from tool.validate_tool import ValidateTool

MAX_ROUND = 10


class TargetFixer(BaseAgent):
  """The Agent to fix the fuzz target."""

  def _initial_prompt(self, result: AnaResult) -> Prompt:
    """Constructs initial prompt of target fixer agent."""
    default_prompt_builder = prompt_builder.DefaultTemplateBuilder(
        model=self.llm,
        ben_name=self.ben_name,
        trial=self.trial,
        benchmark=result.benchmark)
    prompt = default_prompt_builder.build_fix_prompt(
        result.benchmark.target_code, result.analysis_and_suggestion)

    return prompt

  def _initial_csa_prompt(self, result: AnaResult) -> Prompt:
    """Constructs initial csa prompt of target fixer agent."""
    default_prompt_builder = prompt_builder.DefaultTemplateBuilder(
        model=self.llm,
        ben_name=self.ben_name,
        trial=self.trial,
        benchmark=result.benchmark)
    prompt = default_prompt_builder.build_csa_fix_prompt(
        result.benchmark.target_code, result.benchmark.crash_info,
        result.filtered_csa_info)

    return prompt

  def _replace_fuzz_target(self, target_code: str) -> None:
    """Replaces fuzz target in the container."""
    replace_file_content_command = (
        'cat << "EOF" > {file_path}\n{file_content}\nEOF')
    self.validate_tool.execute(
        replace_file_content_command.format(
            file_path=self.validate_tool.benchmark.of_target_path,
            file_content=target_code))

  def _handle_empty_code(self, cur_round: int, response: str,
                         prompt: Prompt) -> Prompt:
    """Handles no fixed fuzz target code from LLM response."""
    logger.warning('ROUND %02d No fixed fuzz target code from LLM response: %s',
                   cur_round,
                   response,
                   ben_name=self.ben_name,
                   trial=self.trial)
    prompt_text = ('No fuzz target code received, please follow the above '
                   'instructions.')
    prompt.append(prompt_text)
    return prompt

  def _validate_tool_reaction(self, cur_round: int, response: str,
                              generated_oss_fuzz_project: str,
                              fix_result: FixResult) -> Optional[Prompt]:
    """Replaces the fuzz target, builds and executes the new fuzz target,
    checks if there is a crash and records it in the FixResult."""
    if self._parse_tag(response, 'code'):
      logger.info('----- ROUND %02d Received code -----',
                  cur_round,
                  ben_name=self.ben_name,
                  trial=self.trial)
      language_suffix_map = {
          'c': 'c',
          'c++': 'cc',
      }
      suffix = language_suffix_map.get(fix_result.benchmark.language, 'log')
      target_code = self._parse_tag(response, 'code')
      with open(
          fix_result.work_dirs.fixed_targets_target(fix_result.trial, suffix),
          'w') as f:
        f.write(target_code)
      fix_result.fixed_target_code = target_code
      self._replace_fuzz_target(target_code)

      # Compile.
      logger.info('Compiling the fuzz target',
                  ben_name=self.ben_name,
                  trial=self.trial)
      start_time = time.time()
      build_process = self.validate_tool.execute('compile')
      end_time = time.time()
      logger.debug('Compilation time: %s',
                   timedelta(seconds=end_time - start_time),
                   ben_name=self.ben_name,
                   trial=self.trial)

      with open(self.validate_tool.build_log_path, 'a+') as log_file:
        log_file.write(build_process.stdout)
        log_file.write(build_process.stderr)

      # Check whether binary exists.
      check_process = self.validate_tool.execute(
          f'ls /out/{fix_result.benchmark.of_target_name}')

      # Copy err.log into work dir.
      try:
        shutil.copyfile(
            os.path.join(
                tool.container_tool.get_build_artifact_dir(
                    generated_oss_fuzz_project, "workspace"), 'err.log'),
            fix_result.work_dirs.repair_error_logs_target(self.trial))
      except FileNotFoundError as e:
        logger.error('Cannot get err.log for %s: %s',
                     generated_oss_fuzz_project,
                     e,
                     ben_name=self.ben_name,
                     trial=self.trial)

      build_result = BuildResult(compile_succeed=build_process.returncode == 0,
                                 binary_exist=check_process.returncode == 0,
                                 returncode=build_process.returncode,
                                 stdout=build_process.stdout,
                                 stderr=build_process.stderr)
      fix_result.build_result = build_result
      if not (build_result.compile_succeed and build_result.binary_exist):
        logger.error('Failed to build the project',
                     ben_name=self.ben_name,
                     trial=self.trial)

        return None

      run_result = self.validate_tool.execute_new_fuzz_target()
      fix_result.run_result = run_result
      fix_result.fix = not run_result.crash

      return None

    prompt = prompt_builder.DefaultTemplateBuilder(model=self.llm,
                                                   ben_name=self.ben_name,
                                                   trial=self.trial).build()
    return self._handle_empty_code(cur_round, response, prompt)

  def execute(self, result_history: list[Result]) -> Result:
    """Executes the agent based on PreResult and AnaResult."""
    logger.info('Executing Target Fixer',
                ben_name=self.ben_name,
                trial=self.trial)
    last_result = result_history[-1]
    second_last_result = result_history[-2]

    if isinstance(last_result, AnaResult) and isinstance(
        second_last_result, PreResult):
      self.validate_tool = ValidateTool(
          benchmark=last_result.benchmark,
          trial=self.trial,
          tool_name='rerun',
          pre_result=second_last_result,
          ana_result=last_result,
          build_log_path=last_result.work_dirs.repair_build_logs_target(
              self.trial),
          run_log_path=last_result.work_dirs.repair_run_logs_target(self.trial))
      if last_result.csa_score > 0.8:
        logger.info('CSA score large than 0.8, use csa fixing prompt.',
                    ben_name=self.ben_name,
                    trial=self.trial)
        prompt = self._initial_csa_prompt(last_result)
        prompt.save(last_result.work_dirs.csa_fix_prompt_target(self.trial))
      else:
        logger.info('CSA score not large than 0.8, use default fixing prompt.',
                    ben_name=self.ben_name,
                    trial=self.trial)
        prompt = self._initial_prompt(last_result)
        prompt.save(last_result.work_dirs.fix_prompt_target(self.trial))
      fix_result = FixResult(benchmark=last_result.benchmark,
                             trial=last_result.trial,
                             work_dirs=last_result.work_dirs,
                             author=last_result.author,
                             chat_history={self.name: []})
      # Only generate fixed fuzz target one time, that is, it ends when
      # there is a fuzz target code
      cur_round = 1
      try:
        client = self.llm.get_chat_client(model=self.llm.get_model())
        while prompt and cur_round < MAX_ROUND:
          fix_result.chat_history[self.name].append(prompt.get())
          logger.info('TargetFixer agent prompt: %s',
                      prompt.get(),
                      ben_name=self.ben_name,
                      trial=self.trial)
          # Currently only support maintaining GPT and Gemini chat window
          response = self.llm.chat_llm(client=client, prompt=prompt)
          fix_result.chat_history[self.name].append(response)
          logger.debug('TargetFixer LLM response: %s',
                       response,
                       ben_name=self.ben_name,
                       trial=self.trial)
          # Each prompt is new
          prompt = self._validate_tool_reaction(
              cur_round, response, second_last_result.env_info.mod_ben_name,
              fix_result)
          cur_round += 1
          self._sleep_random_duration()
      finally:
        # Stop the container
        logger.debug('Stopping the target fixer container %s',
                     self.validate_tool.container_id,
                     ben_name=self.ben_name,
                     trial=self.trial)
        # Temporary termination
        # self.validate_tool.terminate()

      return fix_result

    logger.error("Expected a PreResult and a AnaResult object in results list",
                 ben_name=self.ben_name,
                 trial=self.trial)
    fix_result = FixResult(benchmark=last_result.benchmark,
                           trial=self.trial,
                           work_dirs=last_result.work_dirs,
                           author=last_result.author)
    return fix_result
