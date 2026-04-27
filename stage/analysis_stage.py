"""The Analysis Stage class for analyzing the crash and offering insight to
repair fuzz target."""

import logger
from results import PreResult, Result
from stage.base_stage import BaseStage


class AnalysisStage(BaseStage):
  """Analyzes whether crashes are due to bugs in the fuzz target. Based on
  this analysis, it provides recommendations for refining the fuzz target in
  subsequent stages. Additionally, it prepares to terminate the experimen
  if the fuzz target crashes due to a bug in the project under test."""

  def execute(self, result_history: list[Result]) -> Result:
    """Executes the analysis stage."""
    last_result = result_history[-1]
    logger.debug('Analysis Stage starts',
                 ben_name=self.ben_name,
                 trial=last_result.trial)

    if not isinstance(last_result, PreResult):
      logger.error('AnaResult must follow a PreResult',
                   ben_name=self.ben_name,
                   trial=last_result.trial)
      raise TypeError

    agent = self.get_agent('CrashAnalyzer')
    ana_result = agent.execute(result_history)

    ana_log_path = last_result.work_dirs.ana_logs_target(last_result.trial)
    self.logger.write_chat_history(ana_log_path, ana_result)

    return ana_result
