"""The abstract base class for stages in Arash pipeline."""

import argparse
from abc import ABC, abstractmethod
from typing import Optional

import logger
from agent.base_agent import BaseAgent
from results import Result


class BaseStage(ABC):
  """The abstract base class for stages in Arash pipeline."""

  def __init__(self,
               args: argparse.Namespace,
               ben_name: str,
               trial: int,
               agents: Optional[list[BaseAgent]] = None) -> None:
    self.args = args
    self.ben_name = ben_name
    self.trial = trial
    self.agents: list[BaseAgent] = agents or []
    self.logger = logger.get_trial_logger(ben_name=ben_name, trial=trial)

  def __repr__(self) -> str:
    return self.__class__.__name__

  def add_agent(self, agent: BaseAgent) -> 'BaseStage':
    """Adds an agent for the stage."""
    agent.args = agent.args or self.args
    self.agents.append(agent)
    return self

  def get_agent(self, agent_name: str) -> BaseAgent:
    """Finds the agent by its name."""
    for agent in self.agents:
      if agent.name == agent_name:
        return agent
    raise RuntimeError(f'Agent {agent_name} is undefined')

  @abstractmethod
  def execute(self, result_history: list[Result]) -> Result:
    """Executes the stage-specific actions."""
