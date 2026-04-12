
import os
import re

from kpyutils.tree import *


def add_command(subparsers):
  cmd = subparsers.add_parser("rename", help="rename files by pattern recursively")
  cmd.add_argument("--base", action="store_true", help="keep the original file extension")
  cmd.add_argument("--directory", help="directory in which to search recursively")
  cmd.add_argument("--commit", action="store_true", help="actually rename matching files")
  cmd.add_argument("--overwrite", action="store_true", help="allow rename targets to overwrite existing files")
  cmd.add_argument("source")
  cmd.add_argument("target")
  cmd.set_defaults(func=rename)


def _rename_target_name(source, new_name, keep_extension=False):
  if not keep_extension:
    return new_name
  _, ext = os.path.splitext(source)
  return f"{new_name}{ext}"


def _rename_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None):
  source_path = os.path.abspath(source)
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")

  if os.path.dirname(target) == "":
    target = os.path.join(os.path.dirname(source_path), target)
  target = os.path.abspath(target)
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target file already exists: {target}")

  if display_source is None:
    display_source = source
  if display_target is None:
    display_target = target

  action = "renaming" if commit else "NOT renaming"
  print(f"{action}: {display_source} --> {display_target}")
  if not commit:
    return

  if os.path.exists(target):
    os.remove(target)
  os.rename(source_path, target)


def rename(args):
  root_path = args.directory if args.directory else "."
  source_pattern = re.compile(args.source)

  def do(path):
    match = source_pattern.match(path)
    if not match:
      return

    target = _rename_target_name(path, match.expand(args.target), keep_extension=args.base)
    display_target = target if os.path.dirname(target) else os.path.join(os.path.dirname(path), target)
    _rename_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target)

  handle_file_tree(root_path, handle_leaf=do)
