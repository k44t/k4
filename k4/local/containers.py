
import os
import re
import shutil
import subprocess
import sys

from kpyutils.tree import *


def add_command(subparsers):
  cmd = subparsers.add_parser("containerize", help="put files into a container directory")
  cmd.add_argument("--base", action="store_true", help="when renaming, keep the original file extension")
  cmd.add_argument("--directory", help="directory in which to create the new container")
  cmd.add_argument("--overwrite", action="store_true", help="allow rename targets to overwrite existing files")
  cmd.add_argument("--recursive", action="store_true", help="treat file arguments as regular expressions and containerize each matching file")
  cmd.add_argument("--commit", action="store_true", help="actually move files when --recursive is set")
  cmd.add_argument("--rename", nargs=2, metavar=("PATH", "NEW_NAME"), help="rename the main file in a container, or rename a file inside a container")
  cmd.add_argument("--set-meta", nargs=2, metavar=("KEY", "VALUE"), help="set one metadata key/value pair on a container")
  cmd.add_argument("files", nargs="*", help="files to move, or regular expressions when --recursive is set")
  cmd.set_defaults(func=containerize)


def _common_parent(paths):
  parents = [os.path.dirname(path) for path in paths]
  if len(set(parents)) == 1:
    return parents[0]
  return None


def _container_name(paths, parent):
  names = [os.path.basename(path) for path in paths]

  if len(names) == 1:
    return os.path.join(parent, f"{names[0]}.amc")

  prefix = os.path.commonprefix(names).rstrip(" ._-")
  if prefix:
    return os.path.join(parent, f"{prefix}.amc")

  index = 1
  while True:
    candidate = os.path.join(parent, f"new_container{index}.amc")
    if not os.path.exists(candidate):
      return candidate
    index += 1


def _default_original_name(container_path):
  container_path = os.path.normpath(container_path)
  original_name = os.path.basename(container_path)
  if original_name.endswith(".amc"):
    return original_name[:-4]
  return original_name


def _is_container_path(path):
  normalized = os.path.normpath(path)
  return os.path.isdir(normalized) and (normalized.endswith(".amc") or os.path.isfile(os.path.join(normalized, "#amc.st")))


def _read_container_state_entries(container_path):
  entries = []
  state_path = os.path.join(container_path, "#amc.st")
  if not os.path.isfile(state_path):
    return entries

  with open(state_path) as f:
    for line in f:
      line = line.strip()
      if "::" not in line:
        continue
      key, value = line.split("::", 1)
      entries.append((key.strip(), value.strip()))
  return entries


def _read_container_state(container_path):
  state = {
    "main": None,
    "original-name": _default_original_name(container_path),
  }
  for key, value in _read_container_state_entries(container_path):
    state[key] = value
  return state


def _state_entries_with_update(entries, key, value):
  updated = []
  replaced = False
  for existing_key, existing_value in entries:
    if existing_key == key:
      if not replaced:
        updated.append((key, value))
        replaced = True
    else:
      updated.append((existing_key, existing_value))
  if not replaced:
    updated.append((key, value))
  return updated


def _write_container_state_entries(container_path, entries, commit=True, verbose=True):
  state_path = os.path.join(container_path, "#amc.st")
  if verbose:
    print(f"writing: {state_path}")
  if commit:
    with open(state_path, "w") as f:
      for key, value in entries:
        f.write(f"{key}:: {value}\n")


def _write_container_state_values(container_path, main_name, original_name, commit=True, verbose=True):
  entries = _read_container_state_entries(container_path)
  entries = _state_entries_with_update(entries, "main", main_name)
  entries = _state_entries_with_update(entries, "original-name", original_name)
  _write_container_state_entries(container_path, entries, commit=commit, verbose=verbose)


def _write_container_state(container_path, sources, commit=True, verbose=True):
  main_name = os.path.basename(sources[0])
  original_name = _default_original_name(container_path)
  _write_container_state_values(container_path, main_name, original_name, commit=commit, verbose=verbose)


def _containerize_files(sources, parent, commit=True, verbose=True, action_label=None):
  basenames = [os.path.basename(path) for path in sources]

  if len(set(basenames)) != len(basenames):
    raise ValueError("all source files must have distinct basenames")

  for path in sources:
    if not os.path.exists(path):
      raise ValueError(f"source path does not exist: {path}")
    if not os.path.isfile(path):
      raise ValueError(f"source path is not a file: {path}")

  if parent is None:
    raise ValueError("source files must share a common parent directory unless --directory is provided")
  if not os.path.isdir(parent):
    raise ValueError(f"container parent path is not a directory: {parent}")

  container_path = _container_name(sources, parent)
  if os.path.exists(container_path):
    raise ValueError(f"container already exists: {container_path}")

  if action_label is not None:
    source_label = ", ".join(sources)
    print(f"{action_label}: {source_label} --> {container_path}")

  if verbose:
    print(f"creating container: {container_path}")
  if commit:
    os.mkdir(container_path)

  _write_container_state(container_path, sources, commit=commit, verbose=verbose)

  for path in sources:
    target = os.path.join(container_path, os.path.basename(path))
    if verbose:
      print(f"moving: {path} -> {target}")
    if commit:
      shutil.move(path, target)

  return container_path


def _resolve_container_open_target(container_path):
  state = _read_container_state(container_path)
  if state["main"]:
    main_path = os.path.join(container_path, state["main"])
    if os.path.exists(main_path):
      return main_path
    raise ValueError(f"main file declared in #amc.st does not exist: {main_path}")

  entries = [os.path.join(container_path, entry) for entry in os.listdir(container_path)]
  files = [path for path in entries if os.path.isfile(path)]
  non_state_files = [path for path in files if not os.path.basename(path).startswith("#")]

  if len(files) == 1:
    return files[0]
  if len(non_state_files) == 1:
    return non_state_files[0]
  return container_path


def _open_container(container_path, commit=True):
  target = _resolve_container_open_target(container_path)
  print(f"opening: {target}")
  if commit:
    subprocess.run(["xdg-open", target], check=True)


def _container_path_from_target(path, error_prefix):
  source = os.path.normpath(os.path.abspath(path))
  if _is_container_path(source):
    return source

  container_path = os.path.dirname(source)
  if not container_path.endswith(".amc"):
    raise ValueError(f"{error_prefix} path must be a .amc container or a file inside one")
  return container_path


def _rename_target_name(source, new_name, keep_extension=False):
  if not keep_extension:
    return new_name
  _, ext = os.path.splitext(source)
  return f"{new_name}{ext}"


def _rename_container_target(path, new_name, keep_extension=False, overwrite=False):
  source = os.path.normpath(os.path.abspath(path))
  if _is_container_path(source):
    container_path = source
    entries = [os.path.join(container_path, entry) for entry in os.listdir(container_path)]
    files = [entry for entry in entries if os.path.isfile(entry) and not os.path.basename(entry).startswith("#")]
    if len(files) != 1:
      raise ValueError("container path must contain exactly one non-state file when used with --rename")
    source = files[0]
  else:
    container_path = _container_path_from_target(source, "--rename")
    if not os.path.isfile(source):
      raise ValueError(f"source path is not a file: {source}")

  new_name = _rename_target_name(source, new_name, keep_extension=keep_extension)
  target = os.path.join(container_path, new_name)
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target file already exists: {target}")

  print(f"renaming {source} to {target}")
  if os.path.exists(target):
    os.remove(target)
  os.rename(source, target)

  state = _read_container_state(container_path)
  original_name = state["original-name"]
  _write_container_state_values(container_path, new_name, original_name, commit=True, verbose=False)


def _rename_file_in_container(source, target, commit=True, overwrite=False, display_source=None, display_target=None):
  source_path = os.path.abspath(source)
  container_path = _container_path_from_target(source_path, "--rename")
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")
  if os.path.basename(source_path).startswith("#"):
    raise ValueError(f"cannot rename state file: {source_path}")

  if os.path.dirname(target) == "":
    target = os.path.join(container_path, target)
  target = os.path.abspath(target)
  if os.path.dirname(target) != container_path:
    raise ValueError("--rename may only rename files within their current container")
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target file already exists: {target}")

  if display_source is None:
    display_source = source
  if display_target is None:
    if os.path.dirname(target) == "":
      display_target = os.path.join(os.path.dirname(display_source), target)
    else:
      display_target = target

  action = "renaming" if commit else "NOT renaming"
  print(f"{action}: {display_source} --> {display_target}")
  if not commit:
    return

  if os.path.exists(target):
    os.remove(target)
  os.rename(source_path, target)

  state = _read_container_state(container_path)
  if state["main"] == os.path.basename(source_path):
    original_name = state["original-name"]
    _write_container_state_values(container_path, os.path.basename(target), original_name, commit=True, verbose=False)


def _recursive_rename(args):
  root_path = args.directory if args.directory else "."
  source_pattern = re.compile(args.rename[0])
  target_pattern = args.rename[1]

  def do(path):
    try:
      _container_path_from_target(path, "--rename")
    except ValueError:
      return
    if os.path.basename(path).startswith("#"):
      return

    match = source_pattern.match(path)
    if not match:
      return

    target = _rename_target_name(path, match.expand(target_pattern), keep_extension=args.base)
    display_target = target if os.path.dirname(target) else os.path.join(os.path.dirname(path), target)
    _rename_file_in_container(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target)

  handle_file_tree(root_path, handle_leaf=do)


def _set_container_meta(path, key, value):
  container_path = _container_path_from_target(path, "--set-meta")
  entries = _read_container_state_entries(container_path)
  entries = _state_entries_with_update(entries, key, value)
  print(f"setting meta {key} on {container_path}")
  _write_container_state_entries(container_path, entries, commit=True, verbose=False)


def _recursive_containerize(args):
  root_path = args.directory if args.directory else "."
  patterns = [re.compile(pattern) for pattern in args.files]

  def do(path):
    parts = path.split(os.sep)
    if any(part.endswith(".amc") for part in parts):
      return
    for pattern in patterns:
      if pattern.match(path):
        source = path
        parent = args.directory if args.directory else os.path.dirname(source)
        prefix = "containerizing" if args.commit else "NOT containerizing"
        _containerize_files([source], parent, commit=args.commit, verbose=False, action_label=prefix)
        break

  handle_file_tree(root_path, handle_leaf=do)
def containerize(args):
  print(
    "args:",
    f"base=`{args.base}`",
    f"directory=`{args.directory}`",
    f"recursive=`{args.recursive}`",
    f"commit=`{args.commit}`",
    f"rename=`{args.rename}`",
    f"set_meta=`{args.set_meta}`",
    f"overwrite=`{args.overwrite}`",
    f"files=`{args.files}`",
    file=sys.stderr,
  )

  if args.rename is not None:
    if args.set_meta is not None:
      raise ValueError("--rename cannot be used together with --set-meta")
    if args.recursive:
      if args.files:
        raise ValueError("positional files cannot be used together with --rename --recursive")
      _recursive_rename(args)
      return
    if args.files:
      raise ValueError("positional files cannot be used together with --rename")
    _rename_container_target(args.rename[0], args.rename[1], keep_extension=args.base, overwrite=args.overwrite)
    return

  if args.set_meta is not None:
    if args.recursive:
      raise ValueError("--set-meta cannot be used together with --recursive")
    if len(args.files) != 1:
      raise ValueError("--set-meta requires exactly one target path")
    _set_container_meta(args.files[0], args.set_meta[0], args.set_meta[1])
    return

  if args.recursive:
    if not args.files:
      raise ValueError("containerize --recursive requires at least one pattern")
    _recursive_containerize(args)
    return

  if not args.files:
    raise ValueError("containerize requires at least one file")

  sources = [os.path.normpath(os.path.abspath(path)) for path in args.files]
  if len(sources) == 1 and _is_container_path(sources[0]):
    _open_container(sources[0], commit=True)
    return

  parent = os.path.abspath(args.directory) if args.directory else _common_parent(sources)
  _containerize_files(sources, parent, commit=True, verbose=False, action_label="containerizing")
