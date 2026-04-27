"""The abstract base class for LLM agents in stages."""

import argparse
import random
import re
import subprocess as sp
import time
from abc import ABC, abstractmethod
from typing import Optional

import logger
from llm_toolkit.models import LLM
from llm_toolkit.prompt_builder import DefaultTemplateBuilder
from llm_toolkit.prompts import Prompt
from results import Result
from tool.base_tool import BaseTool


class BaseAgent(ABC):
  """The abstract base class for LLM agents in stages."""

  def __init__(self,
               ben_name: str,
               trial: int,
               llm: LLM,
               tools: Optional[list[BaseTool]] = None,
               args: Optional[argparse.Namespace] = None,
               name: str = ''):
    self.ben_name: str = ben_name
    self.trial: int = trial
    self.llm: LLM = llm
    self.tools: list[BaseTool] = tools or []
    self.args = args
    self.name: str = name or self.__class__.__name__
    self.logger = logger.get_trial_logger(ben_name=ben_name, trial=trial)
    self.chat_history: str = ''  # Communication history between LLM and tool.

  def __repr__(self) -> str:
    return self.__class__.__name__

  def get_tool(self, tool_name: str) -> Optional[BaseTool]:
    """Gets a tool of the agent by name."""
    for tool in self.tools:
      if tool.tool_name == tool_name:
        return tool
    return None

  def _parse_tag(self, response: str, tag: str) -> str:
    """Parses the XML-style tags from LLM response."""
    match = re.search(rf'<{tag}>(.*?)</{tag}>', response, re.DOTALL)
    return match.group(1).strip() if match else ''

  def _format_bash_execution_result(self, process: sp.CompletedProcess) -> str:
    return (f'<bash>\n{process.args}\n</bash>\n'
            f'<return code>\n{process.returncode}\n</return code>\n'
            f'<stdout>\n{process.stdout}\n</stdout>\n'
            f'<stderr>\n{process.stderr}\n</stderr>\n')

  def _container_handle_bash_command(self, cur_round: int, response: str,
                                     tool: BaseTool) -> Prompt:
    """Handles the command from LLM with container tool."""
    command = self._parse_tag(response, 'bash')
    if command:
      prompt_text = self._format_bash_execution_result(tool.execute(command))
    else:
      logger.warning('ROUND %02d No BASH command from LLM response: %s',
                     cur_round,
                     response,
                     ben_name=self.ben_name,
                     trial=self.trial)
      prompt_text = ('No bash command received, Please follow the '
                     'interaction protocols:\n'
                     f'{tool.tutorial()}')
    return DefaultTemplateBuilder(model=self.llm,
                                  ben_name=self.ben_name,
                                  trial=self.trial,
                                  initial=prompt_text).build()

  def _sleep_random_duration(self, min_sec: int = 1, max_sec: int = 60) -> None:
    """Sleeps for a random duration between min_sec and max_sec. Agents uses
    this to avoid exceeding quota limit (e.g., LLM query frequency)."""
    duration = random.randint(min_sec, max_sec)
    logger.debug('Sleeping for %d before the next query',
                 duration,
                 ben_name=self.ben_name,
                 trial=self.trial)
    time.sleep(duration)

  @abstractmethod
  def execute(self, result_history: list[Result]) -> Result:
    """Executes the agent based on previous result."""
