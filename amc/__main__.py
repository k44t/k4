

from .local import image, convert, containers, folderize, rename, trash, meta, find, merge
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

  path_recursive_parent = argparse.ArgumentParser(add_help=False)
  path_recursive_parent.add_argument("--directory", help="base directory for recursive traversal; if not set, `.` is used")
  path_recursive_parent.add_argument("--recursive", action="store_true", help="enable recursive mode where positional values are Python regular expressions matched against discovered full paths")
  path_recursive_parent.add_argument("--match-name", action="store_true", help="with --recursive, match regex patterns against basename only instead of full path")
  path_recursive_parent.add_argument("--directories-only", action="store_true", help="with --recursive, include only directory candidates")
  path_recursive_parent.add_argument("--files-only", action="store_true", help="with --recursive, include only file candidates")

  recursive_container_match_parent = argparse.ArgumentParser(add_help=False)
  recursive_container_match_parent.add_argument("--treat-containers-as-normal-directories", action="store_true", help="disable all special .amc handling and treat container directories/files like ordinary filesystem entries (including `#amc.st`) in recursive mode")
  recursive_container_match_parent.add_argument("--container-content", action="store_true", help="include files within containers as match candidates. `#amc.st` is never matched.")
  recursive_container_match_parent.add_argument("--container-meta", action="store_true", help="with --container-content/--container-content-only, also include `#...` metadata files inside containers as match candidates (except `#amc.st`).")
  recursive_container_match_parent.add_argument("--container-content-only", action="store_true", help="match only files within containers (outside files and container directories are excluded).")
  recursive_container_match_parent.add_argument("--container-only", action="store_true", help="match only container directories (directories ending with .amc or containing `#amc.st`).")

  root_subs = root_parser.add_subparsers(required=True)
  image.add_command(root_subs)
  convert.add_command(root_subs)
  containers.add_command(root_subs, path_recursive_parent=path_recursive_parent)
  containers.add_open_command(root_subs)
  containers.add_goto_command(root_subs)
  containers.add_create_list_command(root_subs)
  containers.add_open_metadata_editor_command(root_subs)
  folderize.add_command(root_subs)
  merge.add_copy_command(root_subs)
  merge.add_move_command(root_subs)
  rename.add_command(root_subs, path_recursive_parent=path_recursive_parent, recursive_container_match_parent=recursive_container_match_parent)
  find.add_command(root_subs, path_recursive_parent=path_recursive_parent, recursive_container_match_parent=recursive_container_match_parent)
  meta.add_command(root_subs, path_recursive_parent=path_recursive_parent)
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
