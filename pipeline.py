"""The Arash main pipeline."""

import argparse
from typing import Optional

import logger
from agent.base_agent import BaseAgent
from results import AnaResult, FixResult, PreResult, Result
from stage.analysis_stage import AnalysisStage
from stage.prep_stage import PrepareStage
from stage.repair_stage import RepairStage


class Pipeline():
  """The Arash main pipeline, consisting of three stages:
    1. Preparation Stage sets up an environment and reproduces the crash.
    2. Analysis Stage analyzes the root cause behind the crash.
    3. Repair Stage fixes the fuzz target and validate."""

  def __init__(self,
               ben_name: str,
               trial: int,
               args: argparse.Namespace,
               analysis_stage_agents: Optional[list[BaseAgent]] = None,
               repair_stage_agents: Optional[list[BaseAgent]] = None):
    self.ben_name = ben_name
    self.trial = trial
    self.args = args
    self.logger = logger.get_trial_logger(ben_name=ben_name, trial=trial)
    self.prep_stage: PrepareStage = PrepareStage(args, ben_name, trial)
    self.analysis_stage: AnalysisStage = AnalysisStage(args, ben_name, trial,
                                                       analysis_stage_agents)
    self.repair_stage: RepairStage = RepairStage(args, ben_name, trial,
                                                 repair_stage_agents)
    logger.debug('Pipeline Initialized', ben_name=ben_name, trial=trial)

  def execute(self, result_history: list[Result]) -> list[Result]:
    """Executes the pipeline."""
    logger.debug('Pipeline Starts', ben_name=self.ben_name, trial=self.trial)

    result_history.append(
        self.prep_stage.execute(result_history=result_history))
    if (not isinstance(result_history[-1], PreResult) or
        not result_history[-1].success):
      logger.error('Pipeline failed at preparation stage',
                   ben_name=self.ben_name,
                   trial=self.trial)
      self.logger.write_result(
          result_status_dir=result_history[-1].work_dirs.status,
          result=result_history[-1])
      return result_history

    result_history.append(
        self.analysis_stage.execute(result_history=result_history))
    if (not isinstance(result_history[-1], AnaResult) or
        not result_history[-1].success):
      logger.error('Pipeline failed at analysis stage',
                   ben_name=self.ben_name,
                   trial=self.trial)
      self.logger.write_result(
          result_status_dir=result_history[-1].work_dirs.status,
          result=result_history[-1])
      return result_history
    if isinstance(result_history[-1],
                  AnaResult) and result_history[-1].true_bug is True:
      logger.info('Pipeline ends early due to true bug',
                  ben_name=self.ben_name,
                  trial=self.trial)
      self.logger.write_result(
          result_status_dir=result_history[-1].work_dirs.status,
          result=result_history[-1])
      return result_history

    result_history.append(
        self.repair_stage.execute(result_history=result_history))
    if (not isinstance(result_history[-1], FixResult) or
        not result_history[-1].success):
      self.logger.write_result(
          result_status_dir=result_history[-2].work_dirs.status,
          result=result_history[-2])
      self.logger.write_result(
          result_status_dir=result_history[-1].work_dirs.status,
          result=result_history[-1])
      logger.error('Pipeline failed at repair stage',
                   ben_name=self.ben_name,
                   trial=self.trial)
      return result_history

    self.logger.write_result(
        result_status_dir=result_history[-2].work_dirs.status,
        result=result_history[-2])
    self.logger.write_result(
        result_status_dir=result_history[-1].work_dirs.status,
        result=result_history[-1])
    logger.debug('Pipeline Ends', ben_name=self.ben_name, trial=self.trial)

    return result_history
