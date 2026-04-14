
import subprocess
import pty
import os
import logging
import secrets
import time
import uuid

log = logging.getLogger("amc")


def run_shell_command(command):
  r = subprocess.run(command, shell=True)
  # print(f"result: {r}")
  return r


def absolute_unique_path(path):
  return os.path.abspath(os.path.expanduser(os.path.expandvars(path)))



def escape_shell_command_list(lst):
  r = list()
  for x in lst:
    if isinstance(x, str):
      r.append(f"'{x.replace("'", "\\'")}'")
  return " ".join(r)

def run_shell_command_with_pty(command, print_command=False):
    if print_command:
      print(f"command: {command}")
    master_fd, slave_fd = pty.openpty()
    process = subprocess.Popen(command, stdout=slave_fd, stderr=slave_fd, shell=True)
    status = process.poll()
    
    while status is not None:
      try:
        output = os.read(master_fd, 1024)
      except OSError:
        pass
      if output:
        print(output.decode(), end='')
      status = process.poll()

    os.close(master_fd)
    os.close(slave_fd)
    print("done")

def log_exception(exception: BaseException):
  log.error(exception)


def make_uuidv7():
  timestamp_ms = time.time_ns() // 1_000_000
  rand_a = secrets.randbits(12)
  rand_b = secrets.randbits(62)
  value = (timestamp_ms << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
  return str(uuid.UUID(int=value))


def _is_semi_root_dir(path):
  marker_path = os.path.join(path, "#semi-root.amc.st")
  return os.path.isfile(marker_path)


def _nearest_semi_root(start_dir):
  current = os.path.abspath(start_dir)
  while True:
    if _is_semi_root_dir(current):
      return current
    parent = os.path.dirname(current)
    if parent == current:
      return current
    current = parent


def nearest_semi_root(path):
  start = os.path.abspath(path)
  if os.path.isfile(start):
    start = os.path.dirname(start)

  current = start
  while True:
    if _is_semi_root_dir(current):
      return current
    parent = os.path.dirname(current)
    if parent == current:
      return None
    current = parent


def resolve_path(path, base_dir=None):
  if base_dir is None:
    base_dir = os.getcwd()

  anchor = path if os.path.isabs(path) else os.path.join(base_dir, path)
  absolute = os.path.abspath(anchor)
  drive, tail = os.path.splitdrive(absolute)
  parts = [part for part in tail.split(os.sep) if part not in ("", ".")]
  resolved_parts = []

  for part in parts:
    if part == "...":
      if resolved_parts:
        start_dir = os.path.join(drive + os.sep, *resolved_parts)
      else:
        start_dir = drive + os.sep
      semi_root = _nearest_semi_root(start_dir)
      _, semi_tail = os.path.splitdrive(os.path.abspath(semi_root))
      resolved_parts = [component for component in semi_tail.split(os.sep) if component]
      continue

    if part == "..":
      if resolved_parts:
        resolved_parts.pop()
      continue

    resolved_parts.append(part)

  if not resolved_parts:
    return drive + os.sep
  return os.path.join(drive + os.sep, *resolved_parts)
