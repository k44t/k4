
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
