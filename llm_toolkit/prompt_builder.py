"""Prompt building tools."""

import os
from abc import abstractmethod
from typing import Any, Optional, Tuple

import logger
from experiment.benchmark import Benchmark
from llm_toolkit import models, prompts

DEFAULT_TEMPLATE_DIR: str = 'prompts/template_xml/'

BUILD_ERROR_SUMMARY = 'The code has the following build issues:'
FUZZ_ERROR_SUMMARY = 'The code can build successfully but has a runtime issue: '

C_PROMPT_HEADERS_TO_ALWAYS_INCLUDES = ['stdio.h', 'stdlib.h', 'stdint.h']


class PromptBuilder:
  """Prompt builder."""

  def __init__(self,
               model: models.LLM,
               ben_name: str,
               trial: int,
               initial: Any = None):
    self._model = model
    self._prompt = model.prompt_type()(initial)
    self.ben_name = ben_name
    self.trial = trial

  @abstractmethod
  def build(self) -> prompts.Prompt:
    """Builds a prompt."""

  @abstractmethod
  def build_ana_prompt(self, target_code: str,
                       crash_info: str) -> prompts.Prompt:
    """Builds an analyzer prompt."""

  def post_process_generated_code(self, generated_code: str) -> str:
    """Allows prompt builder to adjust the generated code."""
    # return the same by default
    return generated_code


class DefaultTemplateBuilder(PromptBuilder):
  """Default builder for C/C++."""

  def __init__(
      self,
      model: models.LLM,
      ben_name: str,
      trial: int,
      initial: Any = None,
      benchmark: Optional[Benchmark] = None,
      template_dir: str = DEFAULT_TEMPLATE_DIR,
  ):
    super().__init__(model, ben_name, trial, initial)
    self.benchmark = benchmark
    self._template_dir = template_dir

    # Load templates.
    self.ana_priming_template_file = self._find_template(
        template_dir, 'ana_priming.txt')
    self.ana_problem_template_file = self._find_template(
        template_dir, 'ana_problem.txt')
    self.ana_code_priming_template_file = self._find_template(
        template_dir, 'ana_code_priming.txt')
    self.ana_code_problem_template_file = self._find_template(
        template_dir, 'ana_code_problem.txt')
    self.fix_priming_template_file = self._find_template(
        template_dir, 'fix_priming.txt')
    self.fix_problem_template_file = self._find_template(
        template_dir, 'fix_problem.txt')
    self.csa_fix_priming_template_file = self._find_template(
        template_dir, 'csa_fix_priming.txt')
    self.csa_fix_problem_template_file = self._find_template(
        template_dir, 'csa_fix_problem.txt')

  def _find_template(self, template_dir: str, template_name: str) -> str:
    """Finds template file based on |template_dir|."""
    preferred_template = os.path.join(template_dir, template_name)
    # Use the preferred template if it exists.
    if os.path.isfile(preferred_template):
      return preferred_template
    # Fall back to the default template.
    default_template = os.path.join(DEFAULT_TEMPLATE_DIR, template_name)
    return default_template

  def build(self) -> prompts.Prompt:
    """Returns a initial prompt."""
    return self._prompt

  def _prepare_prompt(self, priming: str, final_problem: str):
    """Constructs a prompt using the parameters."""
    self._prompt.add_priming(priming)
    self._prompt.add_problem(final_problem)

  def _format_ana_priming(self) -> Tuple[str, int]:
    """Formats a priming for crash analysis based on the template."""
    with open(self.ana_priming_template_file) as f:
      priming = f.read().strip() + '\n'
    priming_prompt = self._prompt.create_prompt_piece(priming, 'system')
    priming_weight = self._model.estimate_token_num(priming_prompt)
    # NOTE: We need to return the priming _as text_ and the weight. Otherwise,
    # in the case of structured prompts, we will create nested structures.
    return priming, priming_weight

  def _format_ana_code_priming(self) -> Tuple[str, int]:
    """Formats a priming for crash analysis (with code)
    based on the template."""
    with open(self.ana_code_priming_template_file) as f:
      priming = f.read().strip() + '\n'
    priming_prompt = self._prompt.create_prompt_piece(priming, 'system')
    priming_weight = self._model.estimate_token_num(priming_prompt)
    # NOTE: We need to return the priming _as text_ and the weight. Otherwise,
    # in the case of structured prompts, we will create nested structures.
    return priming, priming_weight

  def _format_ana_problem(self, target_code: str, crash_info: str,
                          priming_weight: int) -> str:
    """Formats a problem for crash analysis based on the template."""
    with open(self.ana_problem_template_file) as f:
      problem = f.read().strip()
    problem = problem.replace('{CRASH_REPORT}', crash_info.strip())\
                     .replace('{FUZZ_TARGET_CODE}', target_code.strip())

    problem_prompt = self._prompt.create_prompt_piece(problem, 'user')
    problem_weight = self._model.estimate_token_num(problem_prompt)
    prompt_size = priming_weight + problem_weight
    # Add extra 20-tokens redundancy
    prompt_size += 20

    # TODO(maoyi): Handle exceeding situation
    if prompt_size >= self._model.context_window:
      # The estimation is inaccurate
      logger.warning('Problem prompt exceeds context window',
                     ben_name=self.ben_name,
                     trial=self.trial)
    return problem

  def _format_ana_code_problem(self, trimmed_code: str, crash_info: str,
                               priming_weight: int) -> str:
    """Formats a problem for crash analysis (with code)
    based on the template."""
    with open(self.ana_code_problem_template_file) as f:
      problem = f.read().strip()
    problem = problem.replace('{CRASH_REPORT}', crash_info.strip())\
                     .replace('{TRIMMED_CODE}', trimmed_code.strip())

    problem_prompt = self._prompt.create_prompt_piece(problem, 'user')
    problem_weight = self._model.estimate_token_num(problem_prompt)
    prompt_size = priming_weight + problem_weight
    # Add extra 20-tokens redundancy
    prompt_size += 20

    # TODO(maoyi): Handle exceeding situation
    if prompt_size >= self._model.context_window:
      # The estimation is inaccurate
      logger.warning('Problem prompt exceeds context window',
                     ben_name=self.ben_name,
                     trial=self.trial)
    return problem

  def build_ana_prompt(self, target_code: str,
                       crash_info: str) -> prompts.Prompt:
    """Prepares the crash analysis prompt."""
    priming, priming_weight = self._format_ana_priming()
    problem = self._format_ana_problem(target_code, crash_info, priming_weight)

    self._prepare_prompt(priming, problem)
    return self._prompt

  def build_ana_code_prompt(self, trimmed_code: str,
                            crash_info: str) -> prompts.Prompt:
    """Prepares the crash analysis (with code) prompt."""
    priming, priming_weight = self._format_ana_code_priming()
    problem = self._format_ana_code_problem(trimmed_code, crash_info,
                                            priming_weight)

    self._prepare_prompt(priming, problem)
    return self._prompt

  def _format_fix_priming(self) -> Tuple[str, int]:
    """Formats a priming for target repair based on the template."""
    with open(self.fix_priming_template_file) as f:
      priming = f.read().strip() + '\n'
    priming_prompt = self._prompt.create_prompt_piece(priming, 'system')
    priming_weight = self._model.estimate_token_num(priming_prompt)
    # NOTE: We need to return the priming _as text_ and the weight. Otherwise,
    # in the case of structured prompts, we will create nested structures.
    return priming, priming_weight

  def _format_csa_fix_priming(self) -> Tuple[str, int]:
    """Formats a priming for target repair based on the csa template."""
    with open(self.csa_fix_priming_template_file) as f:
      priming = f.read().strip() + '\n'
    priming_prompt = self._prompt.create_prompt_piece(priming, 'system')
    priming_weight = self._model.estimate_token_num(priming_prompt)
    # NOTE: We need to return the priming _as text_ and the weight. Otherwise,
    # in the case of structured prompts, we will create nested structures.
    return priming, priming_weight

  def _format_fix_problem(self, target_code: str, analysis_and_suggestion: str,
                          priming_weight: int) -> str:
    """Formats a problem for target repair based on the template."""
    with open(self.fix_problem_template_file) as f:
      problem = f.read().strip()
    problem = problem.replace('{FUZZ_TARGET_CODE}', target_code.strip())\
                     .replace('{ANALYSIS}', analysis_and_suggestion.strip())\

    problem_prompt = self._prompt.create_prompt_piece(problem, 'user')
    problem_weight = self._model.estimate_token_num(problem_prompt)
    prompt_size = priming_weight + problem_weight
    # Add extra 20-tokens redundancy
    prompt_size += 20

    # TODO(maoyi): Handle exceeding situation
    if prompt_size >= self._model.context_window:
      # The estimation is inaccurate
      logger.warning('Problem prompt exceeds context window',
                     ben_name=self.ben_name,
                     trial=self.trial)
    return problem

  def _format_csa_fix_problem(self, target_code: str, crash_info: str,
                              filtered_csa_info: str,
                              priming_weight: int) -> str:
    """Formats a problem for target repair based on the csa template."""
    with open(self.csa_fix_problem_template_file) as f:
      problem = f.read().strip()
    problem = problem.replace('{FUZZ_TARGET_CODE}', target_code.strip())\
      .replace('{CRASH_REPORT}', crash_info.strip())\
      .replace('{FILTERED_CSA_REPORT}',
               filtered_csa_info.strip())

    problem_prompt = self._prompt.create_prompt_piece(problem, 'user')
    problem_weight = self._model.estimate_token_num(problem_prompt)
    prompt_size = priming_weight + problem_weight
    # Add extra 20-tokens redundancy
    prompt_size += 20

    # TODO(maoyi): Handle exceeding situation
    if prompt_size >= self._model.context_window:
      # The estimation is inaccurate
      logger.warning('Problem prompt exceeds context window',
                     ben_name=self.ben_name,
                     trial=self.trial)
    return problem

  def build_fix_prompt(self, target_code: str,
                       analysis_and_suggestion: str) -> prompts.Prompt:
    """Prepares the target repair prompt."""
    priming, priming_weight = self._format_fix_priming()
    problem = self._format_fix_problem(target_code, analysis_and_suggestion,
                                       priming_weight)

    self._prepare_prompt(priming, problem)
    return self._prompt

  def build_csa_fix_prompt(self, target_code: str, crash_info: str,
                           filtered_csa_info: str) -> prompts.Prompt:
    """Prepares the target repair prompt based on csa analysis."""
    priming, priming_weight = self._format_csa_fix_priming()
    problem = self._format_csa_fix_problem(target_code, crash_info,
                                           filtered_csa_info, priming_weight)

    self._prepare_prompt(priming, problem)
    return self._prompt
