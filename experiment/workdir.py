"""A class to represent the experiment working directory."""

import os
from shutil import rmtree


class WorkDirs:
  """Working directories."""

  def __init__(self, base_dir, keep: bool = False):
    self._base_dir = os.path.realpath(base_dir)
    if os.path.exists(self._base_dir) and not keep:
      # Clear existing directory.
      rmtree(self._base_dir, ignore_errors=True)

    os.makedirs(self._base_dir, exist_ok=True)
    os.makedirs(self.status, exist_ok=True)
    os.makedirs(self.prep_build_logs, exist_ok=True)
    os.makedirs(self.prep_run_logs, exist_ok=True)
    os.makedirs(self.ori_code_logs, exist_ok=True)
    os.makedirs(self.del_comment_logs, exist_ok=True)
    os.makedirs(self.slice_logs, exist_ok=True)
    os.makedirs(self.csa_scan_logs, exist_ok=True)
    os.makedirs(self.csa_compile_logs, exist_ok=True)
    os.makedirs(self.ana_prompts, exist_ok=True)
    os.makedirs(self.ana_logs, exist_ok=True)
    os.makedirs(self.fix_prompts, exist_ok=True)
    os.makedirs(self.csa_fix_prompts, exist_ok=True)
    os.makedirs(self.fix_logs, exist_ok=True)
    os.makedirs(self.fixed_targets, exist_ok=True)
    os.makedirs(self.repair_build_logs, exist_ok=True)
    os.makedirs(self.repair_run_logs, exist_ok=True)

  @property
  def base(self) -> str:
    return self._base_dir

  @property
  def status(self) -> str:
    return os.path.join(self._base_dir, 'status')

  @property
  def prep_build_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'prep_build')

  @property
  def prep_run_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'prep_run')

  @property
  def ori_code_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'ori_code')

  @property
  def del_comment_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'del_comment')

  @property
  def slice_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'slice')

  @property
  def csa_compile_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'csa_compile')

  @property
  def csa_scan_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'csa_scan')

  @property
  def ana_prompts(self) -> str:
    return os.path.join(self._base_dir, 'prompts', 'ana')

  @property
  def ana_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'ana')

  @property
  def fix_prompts(self) -> str:
    return os.path.join(self._base_dir, 'prompts', 'fix')

  @property
  def csa_fix_prompts(self) -> str:
    return os.path.join(self._base_dir, 'prompts', 'csa_fix')

  @property
  def fix_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'fix')

  @property
  def fixed_targets(self) -> str:
    return os.path.join(self._base_dir, 'fixed_targets')

  @property
  def repair_build_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'repair_build')

  @property
  def repair_run_logs(self) -> str:
    return os.path.join(self._base_dir, 'logs', 'repair_run')

  def __str__(self) -> str:
    return f'WorkDirs(base_dir={self._base_dir})'

  def __repr__(self) -> str:
    return f'WorkDirs(base_dir={self._base_dir!r})'

  def prep_build_logs_target(self, trial: int) -> str:
    return os.path.join(self.prep_build_logs, f'{trial}.log')

  def prep_error_logs_target(self, trial: int) -> str:
    return os.path.join(self.prep_build_logs, f'{trial}.err.log')

  def prep_run_logs_target(self, trail: int) -> str:
    return os.path.join(self.prep_run_logs, f'{trail}.log')

  def ori_code_logs_target(self, trial: int) -> str:
    return os.path.join(self.ori_code_logs, f'{trial}.log')

  def del_comment_logs_target(self, trial: int) -> str:
    return os.path.join(self.del_comment_logs, f'{trial}.log')

  def slice_logs_target(self, trial: int) -> str:
    return os.path.join(self.slice_logs, f'{trial}.log')

  def csa_compile_logs_target(self, trial: int) -> str:
    return os.path.join(self.csa_compile_logs, f'{trial}.log')

  def csa_scan_logs_target(self, trial: int) -> str:
    return os.path.join(self.csa_scan_logs, f'{trial}.log')

  def ana_prompt_target(self, trial: int) -> str:
    return os.path.join(self.ana_prompts, f'{trial}.log')

  def ana_logs_target(self, trail: int) -> str:
    return os.path.join(self.ana_logs, f'{trail}.log')

  def fix_prompt_target(self, trial: int) -> str:
    return os.path.join(self.fix_prompts, f'{trial}.log')

  def csa_fix_prompt_target(self, trial: int) -> str:
    return os.path.join(self.csa_fix_prompts, f'{trial}.log')

  def fix_logs_target(self, trail: int) -> str:
    return os.path.join(self.fix_logs, f'{trail}.log')

  def repair_build_logs_target(self, trial: int) -> str:
    return os.path.join(self.repair_build_logs, f'{trial}.log')

  def repair_error_logs_target(self, trial: int) -> str:
    return os.path.join(self.repair_build_logs, f'{trial}.err.log')

  def repair_run_logs_target(self, trail: int) -> str:
    return os.path.join(self.repair_run_logs, f'{trail}.log')

  def fixed_targets_target(self, trial: int, suffix: str) -> str:
    return os.path.join(self.fixed_targets, f'{trial}.{suffix}')
