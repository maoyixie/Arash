"""Run an experiment with one crash."""

import argparse
import logging
import os
from multiprocessing import pool
from typing import Optional

import logger
import pipeline
from agent.crash_analyzer import CrashAnalyzer
from agent.target_fixer import TargetFixer
from experiment import oss_fuzz_checkout
from experiment.benchmark import Benchmark
from experiment.workdir import WorkDirs
from llm_toolkit import models
from results import AggregatedResult, ExperimentResult, Result

# Default LLM hyper-parameters.
MAX_TOKENS: int = 4096
NUM_SAMPLES: int = 2
RUN_TIMEOUT: int = 180
TEMPERATURE: float = 0.4

# WARN: Avoid high value for NUM_ANA for local experiments.
# NUM_ANA controls the number of times to analyze the crash in parallel by each
# experiment, while {arash_run_all.NUM_EXP, default 2} experiments will
# run in parallel.
NUM_ANA = int(os.getenv('LLM_NUM_ANA', '3'))


def prepare(oss_fuzz_dir: str) -> None:
  """Prepares the experiment environment."""
  oss_fuzz_checkout.clone_oss_fuzz(oss_fuzz_dir)
  oss_fuzz_checkout.postprocess_oss_fuzz()


def _pipeline(benchmark: Benchmark, model: models.LLM, args: argparse.Namespace,
              work_dirs: WorkDirs, trial: int) -> ExperimentResult:
  """Runs the predefined 3-stage pipeline for one trial."""
  ben_name = benchmark.ben_name
  trial_logger = logger.get_trial_logger(ben_name=ben_name,
                                         trial=trial,
                                         level=logging.DEBUG)
  trial_logger.info(f'Benchmark: {ben_name} Trial: {trial} Starts')
  p = pipeline.Pipeline(ben_name=ben_name,
                        trial=trial,
                        args=args,
                        analysis_stage_agents=[
                            CrashAnalyzer(ben_name=ben_name,
                                          trial=trial,
                                          llm=model,
                                          args=args)
                        ],
                        repair_stage_agents=[
                            TargetFixer(ben_name=ben_name,
                                        trial=trial,
                                        llm=model,
                                        args=args)
                        ])
  results = p.execute(result_history=[
      Result(benchmark=benchmark, trial=trial, work_dirs=work_dirs)
  ])

  return ExperimentResult(results)


def _pipelines(benchmark: Benchmark, model: models.LLM,
               args: argparse.Namespace,
               work_dirs: WorkDirs) -> AggregatedResult:
  """Runs all trial experiments in their pipelines."""
  # Create a pool of worker processes
  with pool.ThreadPool(processes=NUM_ANA) as p:
    # Initialize thread-local storage in each worker before processing
    task_args = [(benchmark, model, args, work_dirs, trial)
                 for trial in range(1, NUM_ANA + 1)]
    results = p.starmap(_pipeline, task_args)

  return AggregatedResult.from_experiment_result(results)


def run(benchmark: Benchmark, model: models.LLM, args: argparse.Namespace,
        work_dirs: WorkDirs) -> Optional[AggregatedResult]:
  """Analyzes crash."""
  # Save the benchmark in the working base
  Benchmark.to_yaml([benchmark],
                    outdir=work_dirs.base,
                    out_basename='benchmark.yaml')

  return _pipelines(benchmark, model, args, work_dirs)
