"""The data structure of all result kinds."""

import dataclasses
from typing import Any, Optional

import logger
from experiment.benchmark import Benchmark
from experiment.builder_runner import BuildResult, EnvInfo, RunResult, Stacks
from experiment.workdir import WorkDirs


class Result:
  """A benchmark generation result."""
  benchmark: Benchmark
  trial: int
  work_dirs: WorkDirs
  author: Any
  chat_history: dict

  def __init__(
      self,
      benchmark: Benchmark,
      trial: int,
      work_dirs: WorkDirs,
      author: Any = None,
      chat_history: Optional[dict] = None,
  ) -> None:
    self.benchmark = benchmark
    self.trial = trial
    self.work_dirs = work_dirs
    self.author = author
    self.chat_history = chat_history or {}

  def __repr__(self) -> str:
    return (f'{self.__class__.__name__}'
            f'({", ".join(f"{k}={v!r}" for k, v in vars(self).items())})')

  def to_dict(self) -> dict:
    return {
        'ben_name': self.benchmark.ben_name,
        'trial': self.trial,
        'project': self.benchmark.project,
        'language': self.benchmark.language,
        'symptom': self.benchmark.symptom,
        'author': str(self.author),
        'chat_history': self.chat_history,
    }


class PreResult(Result):
  """A benchmark prepare result."""
  build_result: BuildResult
  run_result: RunResult
  env_info: EnvInfo
  prep: bool  # Prep success/failure.
  pre_judge: Optional[bool]
  selected_label: str  # 'ben' crash info or 'new' crash info.
  selected_target_stacks: Optional[Stacks]  # For code extraction.
  ori_code: str  # Original code extraction. Trimmed.
  del_comment_code: str  # Code after comment deletion.
  slice_ast_code: str  # Code after AST slicing.

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               work_dirs: WorkDirs,
               author: Any = None,
               chat_history: Optional[dict] = None,
               build_result: BuildResult = BuildResult(),
               run_result: RunResult = RunResult(),
               env_info: EnvInfo = EnvInfo(),
               prep: bool = False,
               pre_judge: Optional[bool] = None,
               selected_label: str = 'ben',
               selected_target_stacks: Optional[Stacks] = None,
               ori_code: str = '',
               del_comment_code: str = '',
               slice_ast_code: str = '') -> None:
    super().__init__(benchmark, trial, work_dirs, author, chat_history)
    self.build_result = build_result
    self.run_result = run_result
    self.env_info = env_info
    self.prep = prep
    self.pre_judge = pre_judge
    self.selected_label = selected_label
    self.selected_target_stacks = selected_target_stacks
    self.ori_code = ori_code
    self.del_comment_code = del_comment_code
    self.slice_ast_code = slice_ast_code

  def to_dict(self) -> dict:
    return super().to_dict() | {
        'build_result': self.build_result.to_dict(),
        'run_result': self.run_result.to_dict(),
        'env_info': self.env_info.to_dict(),
        'prep': self.prep,
        'pre_judge': self.pre_judge,
        'selected_label': self.selected_label,
        'selected_target_stacks': self.selected_target_stacks,
        'ori_code': self.ori_code,
        'del_comment_code': self.del_comment_code,
        'slice_ast_code': self.slice_ast_code
    }

  @property
  def success(self):
    return self.prep


class AnaResult(Result):
  """A benchmark analysis result."""
  csa_info: str
  filtered_csa_info: str
  csa_score: float
  true_bug: bool | None
  reasoning: str  # LLM reasoning.
  analysis_and_suggestion: str  # LLM analysis_and_suggestion.
  ana: bool  # Analysis success/failure.

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               work_dirs: WorkDirs,
               author: Any = None,
               chat_history: Optional[dict] = None,
               csa_info: str = '',
               filtered_csa_info: str = '',
               csa_score: float = 0.0,
               true_bug: bool | None = None,
               reasoning: str = '',
               analysis_and_suggestion: str = '',
               ana: bool = False) -> None:
    super().__init__(benchmark, trial, work_dirs, author, chat_history)
    self.csa_info = csa_info
    self.filtered_csa_info = filtered_csa_info
    self.csa_score = csa_score
    self.true_bug = true_bug
    self.reasoning = reasoning
    self.analysis_and_suggestion = analysis_and_suggestion
    self.ana = ana

  def to_dict(self) -> dict:
    return super().to_dict() | {
        'csa_info': self.csa_info,
        'filtered_csa_info': self.filtered_csa_info,
        'csa_score': self.csa_score,
        'true_bug': self.true_bug,
        'reasoning': self.reasoning,
        'analysis_and_suggestion': self.analysis_and_suggestion,
        'ana': self.ana
    }

  @property
  def success(self):
    return self.ana


class FixResult(Result):
  """A benchmark repair result."""
  fixed_target_code: str
  build_result: BuildResult
  run_result: RunResult
  fix: bool  # Fixes success/failure.

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               work_dirs: WorkDirs,
               author: Any = None,
               chat_history: Optional[dict] = None,
               fixed_target_code: str = '',
               build_result: BuildResult = BuildResult(),
               run_result: RunResult = RunResult(),
               fix: bool = False) -> None:
    super().__init__(benchmark, trial, work_dirs, author, chat_history)
    self.fixed_target_code = fixed_target_code
    self.build_result = build_result
    self.run_result = run_result
    self.fix = fix

  def to_dict(self) -> dict:
    return super().to_dict() | {
        'fixed_target_code': self.fixed_target_code,
        'build_result': self.build_result.to_dict(),
        'run_result': self.run_result.to_dict(),
        'fix': self.fix
    }

  @property
  def success(self):
    return self.fix


class ExperimentResult:
  """All result history of a benchmark during a trial experiment."""
  history_results: list[Result]

  def __init__(self, history_results: Optional[list[Result]] = None) -> None:
    self.history_results = history_results or []

  def __repr__(self) -> str:
    """Summarizes results for the report."""
    raise NotImplementedError


@dataclasses.dataclass
class AggregatedResult:
  """Aggregated evaluation result."""
  prepare_success: int = 0
  prepare_fail: int = 0
  analyze_success: int = 0  # Premise: prepare success.
  analyze_fail: int = 0  # Premise: prepare success.
  fix_success: int = 0  # Premise: analyze success.
  fix_fail: int = 0  # Premise: analyze success.
  unverified_bug: int = 0  # Prepare/analyze failed, considered as false bug.
  false_bug: int = 0  # Include unverified bug.
  true_bug: int = 0
  fixed_false_bug: int = 0  # Premise: analyze success.
  unfixed_false_bug: int = 0  # Premise: analyze success.

  def __str__(self):
    return (
        f'Prepare Success: {self.prepare_success}, '
        f'Prepare Fail: {self.prepare_fail}, '
        f'Analyze Success(Premise: prepare success): {self.analyze_success}, '
        f'Analyze Fail(Premise: prepare success): {self.analyze_fail}, '
        f'Fix Success(Premise: analyze success): {self.fix_success}, '
        f'Fix Fail(Premise: analyze success): {self.fix_fail}, '
        f'Unverified Bug(Reproduce Failed): {self.unverified_bug}, '
        f'False Bug(Include Unverified Bug): {self.false_bug}, '
        f'True Bug: {self.true_bug}, '
        f'Fixed False Bug: {self.fixed_false_bug}, '
        f'Unfixed False Bug: {self.unfixed_false_bug}')

  @classmethod
  def from_experiment_result(
      cls, trial_results: list[ExperimentResult]) -> 'AggregatedResult':
    """Aggregates experiment history results of all trials in all benchmarks."""
    if not trial_results:
      return AggregatedResult()

    prepare_success = 0
    prepare_fail = 0
    analyze_success = 0
    analyze_fail = 0
    fix_success = 0
    fix_fail = 0
    unverified_bug = 0
    false_bug = 0
    true_bug = 0
    fixed_false_bug = 0
    unfixed_false_bug = 0

    for trial_result_history in trial_results:
      history = trial_result_history.history_results
      final = history[-1]

      #TODO(maoyi): consider final is Result
      # if isinstance(final, Result):
      #   prepare_fail += 1
      #   unverified_bug += 1
      #   false_bug += 1
      #   continue

      if isinstance(final, PreResult):
        prepare_fail += 1
        unverified_bug += 1
        false_bug += 1
        continue

      if isinstance(final, AnaResult):
        prepare_success += 1
        analyze_fail += 1
        unverified_bug += 1
        false_bug += 1
        continue

      if isinstance(final, FixResult):
        prepare_success += 1
        analyze_success += 1

        if not isinstance(history[-2], AnaResult):
          logger.error('Expected a AnaResult before FixResult',
                       ben_name=final.benchmark.ben_name,
                       trial=final.trial)
          raise TypeError
        if history[-2].true_bug:
          true_bug += 1
        else:
          false_bug += 1

        if final.fix:
          fixed_false_bug += 1
          fix_success += 1
        else:
          unfixed_false_bug += 1
          fix_fail += 1

    return AggregatedResult(prepare_success=prepare_success,
                            prepare_fail=prepare_fail,
                            analyze_success=analyze_success,
                            analyze_fail=analyze_fail,
                            fix_success=fix_success,
                            fix_fail=fix_fail,
                            unverified_bug=unverified_bug,
                            false_bug=false_bug,
                            true_bug=true_bug,
                            fixed_false_bug=fixed_false_bug,
                            unfixed_false_bug=unfixed_false_bug)
