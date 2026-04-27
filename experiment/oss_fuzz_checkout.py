"""Tools used for experiments."""

# import atexit
import logging
import os
import shutil
import subprocess as sp
import tempfile

logger = logging.getLogger(__name__)

BUILD_DIR: str = 'build'
GLOBAL_TEMP_DIR: str = ''
OSS_FUZZ_DIR: str = os.path.join(
    os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'oss-fuzz')
CLEAN_UP_OSS_FUZZ = bool(int(os.getenv('OFG_CLEAN_UP_OSS_FUZZ', '1')))
VENV_DIR: str = 'venv'


def _remove_temp_oss_fuzz_repo():
  """Deletes the temporary OSS-Fuzz directory."""
  # Ensure we aren't deleting a real repo someone cares about.
  assert not OSS_FUZZ_DIR.endswith('oss-fuzz')
  try:
    shutil.rmtree(OSS_FUZZ_DIR)
  except PermissionError as e:
    logger.warning('No permission to remove %s: %s', OSS_FUZZ_DIR, e)
  except FileNotFoundError as e:
    logger.warning('No OSS-Fuzz directory %s: %s', OSS_FUZZ_DIR, e)


def _clone_oss_fuzz_repo():
  """Clones OSS-Fuzz for Arash to |OSS_FUZZ_DIR|."""
  clone_command = [
      'git', 'clone', '--branch', 'arash',
      'https://github.com/maoyixie/oss-fuzz.git', OSS_FUZZ_DIR
  ]
  proc = sp.Popen(clone_command,
                  stdout=sp.PIPE,
                  stderr=sp.PIPE,
                  stdin=sp.DEVNULL)
  stdout, stderr = proc.communicate()
  if proc.returncode != 0:
    logger.info(stdout)
    logger.info(stderr)


def _set_temp_oss_fuzz_repo():
  """Creates a temporary directory for OSS-Fuzz repo and update |OSS_FUZZ_DIR|.
  """
  # Holding the temp directory in a global object to ensure it won't be deleted
  # before program ends.
  global GLOBAL_TEMP_DIR
  GLOBAL_TEMP_DIR = tempfile.mkdtemp()
  global OSS_FUZZ_DIR
  OSS_FUZZ_DIR = GLOBAL_TEMP_DIR
  # Temporay diable for debugging
  # atexit.register(_remove_temp_oss_fuzz_repo)
  _clone_oss_fuzz_repo()


def clone_oss_fuzz(oss_fuzz_dir: str = ''):
  """Clones the OSS-Fuzz repository."""
  if oss_fuzz_dir:
    global OSS_FUZZ_DIR
    OSS_FUZZ_DIR = oss_fuzz_dir
  else:
    _set_temp_oss_fuzz_repo()

  if not os.path.exists(OSS_FUZZ_DIR):
    _clone_oss_fuzz_repo()

  if CLEAN_UP_OSS_FUZZ:
    clean_command = ['git', 'clean', '-fxd', '-e', VENV_DIR, '-e', BUILD_DIR]
    sp.run(clean_command,
           capture_output=True,
           stdin=sp.DEVNULL,
           check=True,
           cwd=OSS_FUZZ_DIR)


def postprocess_oss_fuzz() -> None:
  """Prepares the oss-fuzz directory for experiments."""
  # Set up dependencies to run OSS-Fuzz build scripts
  if os.path.exists(os.path.join(OSS_FUZZ_DIR, VENV_DIR)):
    return

  # If already in a virtualenv environment assume all is set up
  if os.environ.get('VIRTUAL_ENV', ''):
    return

  result = sp.run(['python3', '-m', 'venv', VENV_DIR],
                  check=True,
                  capture_output=True,
                  stdin=sp.DEVNULL,
                  cwd=OSS_FUZZ_DIR)
  result = sp.run([
      f'./{VENV_DIR}/bin/pip', 'install', '-r',
      'infra/build/functions/requirements.txt'
  ],
                  check=True,
                  cwd=OSS_FUZZ_DIR,
                  stdin=sp.DEVNULL,
                  capture_output=True)
  if result.returncode:
    logger.info('Failed to postprocess OSS-Fuzz (%s)', OSS_FUZZ_DIR)
    logger.info('stdout: %s', result.stdout)
    logger.info('stderr: %s', result.stderr)


def image_exists(image_name: str) -> bool:
  """Checks if the given |image_name| exits."""
  try:
    all_images = sp.run(['docker', 'images', '--format', '{{.Repository}}'],
                        stdout=sp.PIPE,
                        text=True,
                        check=True).stdout.splitlines()
  except sp.CalledProcessError:
    logger.info('Unable to list all docker images')
    return False
  return image_name in all_images
