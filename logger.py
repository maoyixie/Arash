"""A note-taker module to write experiment logs and result files. It attaches
extra key info to logs and results (such as trial ID...) to help identify log
during debugging and result tracking."""

import json
import logging
import os
from typing import Mapping

from results import Result

FINAL_RESULT_JSON = 'result.json'


class CustomLoggerAdapter(logging.LoggerAdapter):
  """A note-taker to log and record experiment status, key info, and final
  results."""

  def process(self, msg, kwargs):
    # Combine 'extra' dictionaries and modify the message
    kwargs['extra'] = {**(self.extra or {}), **(kwargs.get('extra') or {})}
    return msg, kwargs

  def write_to_file(self, file_path: str, file_content: str) -> None:
    """Writes the |file_content| into a local |file_path|."""
    with open(file_path, 'w') as file:
      file.writelines(file_content)

  def write_result(self, result_status_dir: str, result: Result) -> None:
    """Writes the final result into JSON for report generation."""
    trial_result_dir = os.path.join(result_status_dir, f'{result.trial:02d}')
    os.makedirs(trial_result_dir, exist_ok=True)
    with open(os.path.join(trial_result_dir, FINAL_RESULT_JSON), 'a+') as f:
      json.dump(result.to_dict(), f)

  def write_chat_history(self, file_path: str, result: Result) -> None:
    """Writes chat history."""
    chat_history = format_chat_history(result.chat_history)
    self.write_to_file(file_path, chat_history)


def process_value(value):
  """Recursively process a value, handling lists and dictionaries."""
  if isinstance(value, list):
    return f"[{', '.join(process_value(item) for item in value)}]"
  if isinstance(value, dict):
    return '{' + ', '.join(
        f"{k}: {process_value(v)}" for k, v in value.items()) + '}'
  return str(value)


def format_chat_history(chat_history: dict) -> str:
  """Formats the chat history dictionary into a readable string."""
  return '\n'.join(
      f"{key}: {process_value(value)}" for key, value in chat_history.items())


def debug(msg: object,
          *args: object,
          ben_name: str,
          trial: int,
          exc_info=None,
          stack_info: bool = False,
          stacklevel: int = 1,
          extra: Mapping[str, object] | None = None,
          **kwargs: object) -> None:
  return get_trial_logger(ben_name=ben_name,
                          trial=trial).debug(msg,
                                             *args,
                                             exc_info=exc_info,
                                             stack_info=stack_info,
                                             stacklevel=stacklevel,
                                             extra=extra,
                                             **kwargs)


def info(msg: object,
         *args: object,
         ben_name: str,
         trial: int,
         exc_info=None,
         stack_info: bool = False,
         stacklevel: int = 1,
         extra: Mapping[str, object] | None = None,
         **kwargs: object) -> None:
  return get_trial_logger(ben_name=ben_name,
                          trial=trial).info(msg,
                                            *args,
                                            exc_info=exc_info,
                                            stack_info=stack_info,
                                            stacklevel=stacklevel,
                                            extra=extra,
                                            **kwargs)


def warning(msg: object,
            *args: object,
            ben_name: str,
            trial: int,
            exc_info=None,
            stack_info: bool = False,
            stacklevel: int = 1,
            extra: Mapping[str, object] | None = None,
            **kwargs: object) -> None:
  return get_trial_logger(ben_name=ben_name,
                          trial=trial).warning(msg,
                                               *args,
                                               exc_info=exc_info,
                                               stack_info=stack_info,
                                               stacklevel=stacklevel,
                                               extra=extra,
                                               **kwargs)


def error(msg: object,
          *args: object,
          ben_name: str,
          trial: int,
          exc_info=None,
          stack_info: bool = False,
          stacklevel: int = 1,
          extra: Mapping[str, object] | None = None,
          **kwargs: object) -> None:
  return get_trial_logger(ben_name=ben_name,
                          trial=trial).error(msg,
                                             *args,
                                             exc_info=exc_info,
                                             stack_info=stack_info,
                                             stacklevel=stacklevel,
                                             extra=extra,
                                             **kwargs)


def get_trial_logger(name: str = __name__,
                     ben_name: str = '',
                     trial: int = 0,
                     level=logging.DEBUG) -> CustomLoggerAdapter:
  """Sets up or retrieves a thread-local CustomLoggerAdapter for each thread."""
  logger = logging.getLogger(name)
  if not logger.handlers:
    formatter = logging.Formatter(
        fmt=('%(asctime)s [Benchmark: %(ben_name)s] [Trial ID: %(trial)02d] '
             '%(levelname)s [%(module)s.%(funcName)s]: %(message)s'),
        datefmt='%Y-%m-%d %H:%M:%S')
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False

  return CustomLoggerAdapter(logger, {'ben_name': ben_name, 'trial': trial})
