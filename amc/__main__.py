

from .local import image, convert, containers, folderize, rename, trash
import argparse
import shutil
import subprocess
import sys


def report_error(message, gui=False):
  print(message, file=sys.stderr, flush=True)
  if not gui:
    return
  if shutil.which("zenity") is None:
    return
  subprocess.run([
    "zenity",
    "--error",
    "--title=AMC error",
    f"--text={message}",
  ], check=False)

def main(args=None):
  root_parser = argparse.ArgumentParser(prog="amc")
  root_parser.add_argument("--gui", action="store_true", help="show command errors via zenity")
  root_subs = root_parser.add_subparsers(required=True)
  image.add_command(root_subs)
  convert.add_command(root_subs)
  containers.add_command(root_subs)
  containers.add_open_command(root_subs)
  containers.add_create_list_command(root_subs)
  containers.add_open_metadata_editor_command(root_subs)
  folderize.add_command(root_subs)
  rename.add_command(root_subs)
  trash.add_command(root_subs)

  parsed_args = root_parser.parse_args(args=args)
  try:
    result = parsed_args.func(parsed_args)
    if isinstance(result, int):
      return result
    return 0
  except KeyboardInterrupt:
    message = "error: interrupted"
    report_error(message, gui=parsed_args.gui)
    return 130
  except Exception as ex:
    message = f"error: {ex}"
    report_error(message, gui=parsed_args.gui)
    return 1

if __name__ == "__main__":
  raise SystemExit(main())
