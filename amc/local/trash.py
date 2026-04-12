
import os
import shutil
import subprocess


def add_command(subparsers):
  cmd = subparsers.add_parser(
    "trash",
    help="move files or directories to trash",
    description="Move files or directories to the freedesktop/XDG trash using trash-cli. This is intended to work around bind-mount trash failures seen with GNOME/GIO.",
  )
  cmd.add_argument("paths", nargs="+", help="files or directories to move to trash")
  cmd.set_defaults(func=trash)


def _trash_command():
  for command in ["trash-put", "trash"]:
    if shutil.which(command) is not None:
      return command
  raise RuntimeError("trash-cli is not installed; install a command such as `trash-put`")


def trash(args):
  command = _trash_command()
  paths = [os.path.abspath(path) for path in args.paths]
  result = subprocess.run([command, *paths], check=False)
  if result.returncode != 0:
    raise RuntimeError(f"{command} failed with exit code {result.returncode}")
