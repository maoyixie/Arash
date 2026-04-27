"""The abstract base class for tools to gather information or perform
specific actions."""

import os
from abc import ABC, abstractmethod
from typing import Any

import logger
from experiment.benchmark import Benchmark

TOOL_TUTORIAL_DIR = os.path.join('prompts', 'tool')


class BaseTool(ABC):
  """Abstract base class for tools to interact with various environments or
  perform actions. Provides a common interface for creating tool-specific
  guides and executing commands."""

  def __init__(self,
               benchmark: Benchmark,
               trial: int,
               tool_name: str = '') -> None:
    self.benchmark = benchmark
    self.trial = trial
    # The name of the tool.
    self.tool_name: str = tool_name or self.__class__.__name__
    self.logger = logger.get_trial_logger(ben_name=benchmark.ben_name,
                                          trial=trial)

  def _get_tutorial_file_content(self, filename: str) -> str:
    tutorial_path = os.path.join(TOOL_TUTORIAL_DIR, filename)
    with open(tutorial_path) as tool_tutorial_path:
      return tool_tutorial_path.read()

  @abstractmethod
  def tutorial(self) -> str:
    """Constructs a guide for LLM, e.g., based on self.command_usages."""

  @abstractmethod
  def execute(self, command: str) -> Any:
    """Executes tool based on the command."""
