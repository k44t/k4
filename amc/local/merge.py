
import os
import shutil
import sys

from kpyutils.kiify import TabbedShiftexStream


def add_copy_command(subparsers):
  cmd = subparsers.add_parser(
    "copy",
    help="copy one directory tree into another with merge semantics",
    description="Merge SOURCE directory contents into TARGET directory. The full merge plan is computed before any filesystem changes. Existing target files are preserved unless --overwrite is set. Without --commit, actions are only logged.",
  )
  cmd.add_argument("--commit", action="store_true", help="actually perform copy operations; without it, only print the planned merge tree")
  cmd.add_argument("--overwrite", action="store_true", help="allow existing target files to be overwritten during merge")
  cmd.add_argument("source", help="source directory tree")
  cmd.add_argument("target", help="target directory tree")
  cmd.set_defaults(func=copy_tree)


def add_move_command(subparsers):
  cmd = subparsers.add_parser(
    "move",
    help="move one directory tree into another with merge semantics",
    description="Merge SOURCE directory contents into TARGET directory by moving files. The full merge plan is computed before any filesystem changes. Existing target files are preserved unless --overwrite is set. Without --commit, actions are only logged.",
  )
  cmd.add_argument("--commit", action="store_true", help="actually perform move operations; without it, only print the planned merge tree")
  cmd.add_argument("--overwrite", action="store_true", help="allow existing target files to be overwritten during merge")
  cmd.add_argument("source", help="source directory tree")
  cmd.add_argument("target", help="target directory tree")
  cmd.set_defaults(func=move_tree)


def _validate_dirs(source, target):
  source_path = os.path.abspath(source)
  target_path = os.path.abspath(target)

  if not os.path.isdir(source_path):
    raise ValueError(f"source path is not a directory: {source_path}")
  if not os.path.isdir(target_path):
    raise ValueError(f"target path is not a directory: {target_path}")
  if os.path.normpath(source_path) == os.path.normpath(target_path):
    raise ValueError("source and target must be different directories")
  if os.path.commonpath([source_path, target_path]) == source_path:
    raise ValueError("target directory must not be inside source directory")

  return source_path, target_path


def _compute_plan(source_path, target_path, overwrite=False, commit=False):
  directory_status = {}
  file_status = {}
  operations = []
  errors = []

  for root, dirs, files in os.walk(source_path):
    dirs.sort()
    files.sort()
    rel_root = os.path.relpath(root, source_path)

    blocked_dirs = []

    for directory_name in dirs:
      rel_directory = directory_name if rel_root == "." else os.path.join(rel_root, directory_name)
      source_directory = os.path.join(source_path, rel_directory)
      target_directory = os.path.join(target_path, rel_directory)
      if os.path.exists(target_directory) and not os.path.isdir(target_directory):
        directory_status[rel_directory] = "ERROR - TARGET IS FILE"
        errors.append(f"cannot merge directory into existing file: {target_directory}")
        blocked_dirs.append(directory_name)
        continue
      if os.path.isdir(source_directory) and os.path.isdir(target_directory):
        directory_status[rel_directory] = "MERGING" if commit else "NOT merging"
      else:
        directory_status[rel_directory] = "adding" if commit else "NOT adding"

    for directory_name in blocked_dirs:
      dirs.remove(directory_name)

    for file_name in files:
      rel_file = file_name if rel_root == "." else os.path.join(rel_root, file_name)
      source_file = os.path.join(source_path, rel_file)
      target_file = os.path.join(target_path, rel_file)

      if os.path.isdir(target_file):
        file_status[rel_file] = "ERROR - TARGET IS DIRECTORY"
        errors.append(f"cannot merge file into existing directory: {target_file}")
        operations.append((source_file, target_file, "skip"))
        continue

      if os.path.isfile(target_file):
        if overwrite:
          if commit:
            file_status[rel_file] = "OVERWRITING"
          else:
            file_status[rel_file] = "NOT overwriting"
          operations.append((source_file, target_file, "overwrite"))
        else:
          file_status[rel_file] = "ERROR - ALREADY EXISTS"
          errors.append(f"target file already exists: {target_file}")
          operations.append((source_file, target_file, "skip"))
      else:
        file_status[rel_file] = "adding" if commit else "NOT adding"
        operations.append((source_file, target_file, "copy"))

  return directory_status, file_status, operations, errors


def _children_maps(directory_status, file_status):
  dir_children = {}
  file_children = {}

  for rel_directory in directory_status.keys():
    parent = os.path.dirname(rel_directory)
    if parent == "":
      parent = "."
    name = os.path.basename(rel_directory)
    dir_children.setdefault(parent, set()).add(name)

  for rel_file in file_status.keys():
    parent = os.path.dirname(rel_file)
    if parent == "":
      parent = "."
    name = os.path.basename(rel_file)
    file_children.setdefault(parent, set()).add(name)

  return dir_children, file_children


def _print_tree(directory_status, file_status):
  stream = TabbedShiftexStream(sys.stdout)
  dir_children, file_children = _children_maps(directory_status, file_status)
  wrote_line = False

  def write_line(text):
    nonlocal wrote_line
    if wrote_line:
      stream.newline()
    stream.print(text)
    wrote_line = True

  def walk(parent_rel):
    for directory_name in sorted(dir_children.get(parent_rel, set())):
      rel_directory = directory_name if parent_rel == "." else os.path.join(parent_rel, directory_name)
      write_line(f"{directory_status[rel_directory]}:: {directory_name}")
      stream.indent()
      walk(rel_directory)
      stream.dedent()

    for file_name in sorted(file_children.get(parent_rel, set())):
      rel_file = file_name if parent_rel == "." else os.path.join(parent_rel, file_name)
      write_line(f"{file_status[rel_file]}:: {file_name}")

  walk(".")
  if wrote_line:
    stream.newline()
  return wrote_line


def _perform_copy(operations):
  for source_file, target_file, mode in operations:
    if mode == "skip":
      continue
    parent = os.path.dirname(target_file)
    if parent and not os.path.exists(parent):
      os.makedirs(parent, exist_ok=True)
    if mode == "overwrite" and os.path.exists(target_file):
      os.remove(target_file)
    shutil.copy2(source_file, target_file)


def _perform_move(operations):
  for source_file, target_file, mode in operations:
    if mode == "skip":
      continue
    parent = os.path.dirname(target_file)
    if parent and not os.path.exists(parent):
      os.makedirs(parent, exist_ok=True)
    if mode == "overwrite" and os.path.exists(target_file):
      os.remove(target_file)
    shutil.move(source_file, target_file)


def _remove_empty_directories(root_dir):
  for current, dirs, _files in os.walk(root_dir, topdown=False):
    dirs.sort()
    if current == root_dir:
      continue
    if not os.listdir(current):
      os.rmdir(current)
  if not os.listdir(root_dir):
    os.rmdir(root_dir)


def _merge(args, mode):
  source_path, target_path = _validate_dirs(args.source, args.target)
  directory_status, file_status, operations, errors = _compute_plan(
    source_path,
    target_path,
    overwrite=args.overwrite,
    commit=args.commit,
  )

  _print_tree(directory_status, file_status)

  if errors:
    print("ERRORS were encountered when computing the merge.")
    return 1

  if not args.commit:
    return

  if mode == "copy":
    _perform_copy(operations)
    return

  _perform_move(operations)
  _remove_empty_directories(source_path)


def copy_tree(args):
  return _merge(args, mode="copy")


def move_tree(args):
  return _merge(args, mode="move")
