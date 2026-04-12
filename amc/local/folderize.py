
import os
import shutil

from .containers import _common_parent, _derived_group_path
from ..util import make_uuidv7


def add_command(subparsers):
  cmd = subparsers.add_parser(
    "folderize",
    help="move paths into a new folder",
    description="Move the given files or directories into a newly created folder. Without --directory, the source paths must share a common parent directory. The folder name is derived from the source basenames using the same common-prefix logic as container creation unless --folder-name is provided. By default the derived name excludes the file extension; use --include-extension to include it.",
  )
  cmd.add_argument("--directory", help="destination parent directory for the new folder; without it, source files must share a common parent directory")
  cmd.add_argument("--folder-name", help="exact name for the new folder inside the destination parent directory")
  cmd.add_argument("--include-extension", action="store_true", help="include file extensions when deriving the folder name")
  cmd.add_argument("files", nargs="+", help="files or directories to move into the new folder")
  cmd.set_defaults(func=folderize)


def _folder_path(paths, parent, folder_name=None, include_extension=False):
  return _derived_group_path(paths, parent, explicit_name=folder_name, include_extension=include_extension)


def _temporary_folder_path(folder_path):
  parent = os.path.dirname(folder_path)
  name = os.path.basename(folder_path)
  while True:
    candidate = os.path.join(parent, f"{name}.tmp{make_uuidv7()}")
    if not os.path.exists(candidate):
      return candidate


def folderize(args):
  sources = [os.path.normpath(os.path.abspath(path)) for path in args.files]
  basenames = [os.path.basename(path) for path in sources]

  if len(set(basenames)) != len(basenames):
    raise ValueError("all source files must have distinct basenames")

  for path in sources:
    if not os.path.exists(path):
      raise ValueError(f"source path does not exist: {path}")
    if not os.path.isfile(path) and not os.path.isdir(path):
      raise ValueError(f"source path must be a file or directory: {path}")

  parent = os.path.abspath(args.directory) if args.directory else _common_parent(sources)
  if parent is None:
    raise ValueError("source paths must share a common parent directory unless --directory is provided")
  if not os.path.isdir(parent):
    raise ValueError(f"folder parent path is not a directory: {parent}")

  folder_path = _folder_path(sources, parent, folder_name=args.folder_name, include_extension=args.include_extension)
  source_set = set(sources)
  create_path = folder_path
  rename_after_move = False
  if os.path.exists(folder_path) and folder_path not in source_set:
    raise ValueError(f"folder already exists: {folder_path}")

  if folder_path in source_set:
    create_path = _temporary_folder_path(folder_path)
    rename_after_move = True

  print(f"creating folder: {create_path}")
  os.mkdir(create_path)

  for path in sources:
    target = os.path.join(create_path, os.path.basename(path))
    print(f"moving: {path} -> {target}")
    shutil.move(path, target)

  if rename_after_move:
    print(f"renaming: {create_path} -> {folder_path}")
    os.rename(create_path, folder_path)
