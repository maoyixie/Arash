"""The Repair Stage class for repairing the fuzz target and validating the
new fuzz target by means of execution."""

import logger
from results import AnaResult, Result
from stage.base_stage import BaseStage


class RepairStage(BaseStage):
  """Repairs the fuzz target based on the insight from analysis stage. It
  executes the new fuzz target with same testcase. If there is no crash,
  it regards the repair successful, otherwise it regards the repair failed."""

  def execute(self, result_history: list[Result]) -> Result:
    """Executes the repair stage."""
    last_result = result_history[-1]
    logger.debug('Repair Stage starts',
                 ben_name=self.ben_name,
                 trial=last_result.trial)

    if not isinstance(last_result, AnaResult):
      logger.error('FixResult must follow a AnaResult',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      raise TypeError

    agent = self.get_agent('TargetFixer')
    fix_result = agent.execute(result_history)

    fix_log_path = last_result.work_dirs.fix_logs_target(last_result.trial)
    self.logger.write_chat_history(fix_log_path, fix_result)

    return fix_result
