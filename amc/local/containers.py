
import os
import re
import shutil
import subprocess
import json

from kpyutils.files import sanitize_filename
from kpyutils.tree import *
from ..util import make_uuidv7, resolve_path, nearest_semi_root


def add_command(subparsers, path_recursive_parent=None):
  parents = [path_recursive_parent] if path_recursive_parent is not None else []
  cmd = subparsers.add_parser(
    "containerize",
    parents=parents,
    help="create, open, rename, and manage .amc containers",
    description="Manage .amc container directories. Without mode flags, positional file arguments are wrapped into a new container. A single positional .amc directory is opened instead. With --recursive, positional arguments are regular expressions matched against the full discovered path.",
  )
  cmd.add_argument("--base", action="store_true", help="with --rename, replace only the basename and keep the matched file's extension")
  cmd.add_argument("--dry-run", action="store_true", help="print planned actions without changing files; overrides --commit and also applies to non-recursive open, rename, set-meta, and container creation")
  cmd.add_argument("--overwrite", action="store_true", help="with --rename, allow an existing target file to be replaced; otherwise rename errors on existing targets")
  cmd.add_argument("--sanitize-name", action="store_true", help="with --rename, sanitize only the resulting filename by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`)")
  cmd.add_argument("--sanitize-path", action="store_true", help="with --rename, sanitize the full resulting target string before path handling by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`)")
  cmd.add_argument("--commit", action="store_true", help="for recursive operations, actually perform changes; ignored when --dry-run is given")
  cmd.add_argument("--rename", nargs=2, metavar=("PATH", "NEW_NAME"), help="non-recursive: rename the main file in a container, or a specific file inside one; recursive: treat the two values as source-regex and target-pattern, where the source is a Python regular expression and the target is expanded with Python re.Match.expand() backreferences such as `\\1` or `\\g<name>`; in recursive mode the target applies only to the filename inside the current container and must not create subdirectories or move the file outside that container")
  cmd.add_argument("--set-meta", nargs=2, metavar=("KEY", "VALUE"), help="set one arbitrary `key:: value` pair in #amc.st for the target container")
  cmd.add_argument("files", nargs="*", help="plain mode: files to place into a new container; recursive mode: Python regular expressions matched against full discovered paths")
  cmd.set_defaults(func=containerize)


def add_open_command(subparsers):
  cmd = subparsers.add_parser(
    "open",
    help="open files, directories, or .amc containers",
    description="Open one or more paths with xdg-open. For .amc container directories, open the container main target. For .amcl.st files, read `KEY:: PATH` entries and resolve `./` relative to the list file directory, `.../` relative to the nearest semi-root (a directory containing `#semi-root.amc.st`, searched upward), and absolute paths directly.",
  )
  cmd.add_argument("paths", nargs="+", help="path(s) to open")
  cmd.set_defaults(func=open_paths)


def add_goto_command(subparsers):
  cmd = subparsers.add_parser(
    "goto",
    help="open containing locations for paths",
    description="Open one or more containing locations with xdg-open. For .amc container directories, open the container directory itself. For directories, open the directory itself. For files, open the parent directory. For .amcl.st files, resolve list entries recursively and apply the same rule to each resolved target.",
  )
  cmd.add_argument("paths", nargs="+", help="path(s) or .amcl.st list(s) to resolve and open")
  cmd.set_defaults(func=goto_paths)


def add_create_list_command(subparsers):
  cmd = subparsers.add_parser(
    "create-list",
    help="create an .amcl.st list from ordered paths",
    description="Create an .amcl.st list from the given paths in order. Each line is written as `KEY:: ./relative/path`, where KEY is the container uuidv7 for .amc containers and `-` for non-container paths. Input paths support semi-root resolution (`.../`), where a semi-root is a directory containing `#semi-root.amc.st` searched upward from the current anchor. With --absolute, paths are written as absolute paths instead. With --semi-rooted, paths are written as `.../relative/path` from the nearest semi-root. Use --list-path to set the output file exactly, or --directory to choose the output directory while deriving the list filename like container creation. If neither is given, the current working directory is used for derived output.",
  )
  cmd.add_argument("--absolute", action="store_true", help="write absolute paths in the list instead of ./relative/path entries")
  cmd.add_argument("--semi-rooted", action="store_true", help="write paths as `.../relative/path` using nearest semi-root (directory containing `#semi-root.amc.st`)")
  cmd.add_argument("--combine", action="store_true", help="treat positional inputs as a mix of paths and .amcl.st lists, and combine list entries plus direct paths into one output list")
  cmd.add_argument("--directory", help="directory in which the list should be created; must not be used together with --list-path")
  cmd.add_argument("--list-path", help="exact output path for the .amcl.st list file; must not be used together with --directory")
  cmd.add_argument("paths", nargs="+", help="ordered paths to include in the list")
  cmd.set_defaults(func=create_list)


def add_open_metadata_editor_command(subparsers):
  cmd = subparsers.add_parser(
    "open-metadata-editor",
    help="open container in configured metadata editor",
    description="Run the configured metadata editor binary from ~/.config/amc/config.json (`metadata-editor`) and pass the .amc container path as the sole argument.",
  )
  cmd.add_argument("path", help="container path or path inside a container")
  cmd.set_defaults(func=open_metadata_editor)


def _common_parent(paths):
  parents = [os.path.dirname(path) for path in paths]
  if len(set(parents)) == 1:
    return parents[0]
  return None


def _derived_group_path(paths, parent, suffix="", default_prefix="new_folder", explicit_name=None, include_extension=True):
  if explicit_name is not None:
    if explicit_name == "":
      raise ValueError("target name must not be empty")
    if os.path.basename(explicit_name) != explicit_name:
      raise ValueError(f"target name must be a single path component: {explicit_name}")
    return os.path.join(parent, f"{explicit_name}{suffix}")

  names = [os.path.basename(path) for path in paths]
  if not include_extension:
    names = [os.path.splitext(name)[0] for name in names]

  if len(names) == 1:
    return os.path.join(parent, f"{names[0]}{suffix}")

  prefix = os.path.commonprefix(names).rstrip(" ._-")
  if prefix:
    return os.path.join(parent, f"{prefix}{suffix}")

  index = 1
  while True:
    candidate = os.path.join(parent, f"{default_prefix}{index}{suffix}")
    if not os.path.exists(candidate):
      return candidate
    index += 1


def _container_name(paths, parent):
  return _derived_group_path(paths, parent, suffix=".amc", default_prefix="new_container", include_extension=True)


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


def _state_entries_with_uuidv7(entries):
  has_uuidv7 = any(key == "uuidv7" for key, _ in entries)
  if has_uuidv7:
    return entries
  return [("uuidv7", make_uuidv7()), *entries]


def _write_container_state_entries(container_path, entries, commit=True, verbose=True):
  state_path = os.path.join(container_path, "#amc.st")
  entries = _state_entries_with_uuidv7(entries)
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
    if state["main"] == ".":
      return container_path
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


def _open_container(container_path):
  target = _resolve_container_open_target(container_path)
  _open_path(target)


def _open_path(target):
  print(f"opening: {target}")
  subprocess.run(["xdg-open", target], check=True)


def _read_aml_targets(list_path):
  targets = []
  base_dir = os.path.dirname(list_path)
  print(f"reading list: {list_path}")
  with open(list_path) as f:
    for raw_line in f:
      line = raw_line.strip()
      if line == "":
        continue
      if "::" not in line:
        raise ValueError(f"aml entries must use `KEY:: ./path` syntax: {list_path}: {line}")
      key, path = line.split("::", 1)
      key = key.strip()
      path = path.strip()
      if key == "":
        raise ValueError(f"aml entry key must not be empty: {list_path}: {line}")
      if path.startswith("./") or path.startswith(".../"):
        target = resolve_path(path, base_dir=base_dir)
        print(f"  list entry: {key} -> {target}")
        targets.append(target)
        continue
      if os.path.isabs(path):
        target = resolve_path(path, base_dir=base_dir)
        print(f"  list entry: {key} -> {target}")
        targets.append(target)
        continue
      raise ValueError(f"aml entry paths must start with `./`, `.../` (semi-root), or be absolute: {list_path}: {line}")
  return targets


def _container_uuidv7(container_path):
  for key, value in _read_container_state_entries(container_path):
    if key == "uuidv7":
      return value
  raise ValueError(f"container is missing uuidv7: {container_path}")


def _aml_relative_path(list_dir, target_path):
  relative_path = os.path.relpath(target_path, list_dir)
  if relative_path.startswith("../") or relative_path == "..":
    raise ValueError(f"list entry resolves outside the list directory tree and cannot be expressed as ./path: {target_path}")
  if relative_path == ".":
    raise ValueError(f"list entry cannot point at the list directory itself: {target_path}")
  return f"./{relative_path}"


def _aml_semi_rooted_path(target_path):
  semi_root = nearest_semi_root(target_path)
  if semi_root is None:
    raise ValueError(f"path does not resolve to an existing semi-root: {target_path}")
  relative_path = os.path.relpath(target_path, semi_root)
  if relative_path == ".":
    return ".../."
  return f".../{relative_path}"


def _aml_entry_for_path(list_dir, path, absolute=False, semi_rooted=False):
  absolute_path = os.path.normpath(os.path.abspath(path))
  key = "-"
  if _is_container_path(absolute_path):
    key = _container_uuidv7(absolute_path)
  if absolute:
    entry_path = absolute_path
  elif semi_rooted:
    entry_path = _aml_semi_rooted_path(absolute_path)
  else:
    entry_path = _aml_relative_path(list_dir, absolute_path)
  return f"{key}:: {entry_path}"


def _create_list_output_path(paths, directory=None, list_path=None):
  if directory is not None and list_path is not None:
    raise ValueError("--directory must not be used together with --list-path")

  if list_path is not None:
    output_path = os.path.normpath(os.path.abspath(list_path))
    parent = os.path.dirname(output_path)
    if not os.path.isdir(parent):
      raise ValueError(f"list output parent path is not a directory: {parent}")
    return output_path

  parent = os.path.abspath(directory) if directory else os.getcwd()
  if not os.path.isdir(parent):
    raise ValueError(f"list output directory is not a directory: {parent}")

  list_base_path = _derived_group_path(paths, parent, suffix="", default_prefix="new_list", include_extension=True)
  list_base_name = os.path.basename(list_base_path)
  if list_base_name.endswith(".amcl.st"):
    list_base_name = list_base_name[:-8]
  if list_base_name.endswith(".amc"):
    list_base_name = list_base_name[:-4]
  return os.path.join(parent, f"{list_base_name}.amcl.st")


def _combined_sources(paths):
  expanded = []

  def extend_from(path, active_lists=None):
    if active_lists is None:
      active_lists = set()

    normalized = os.path.normpath(os.path.abspath(path))
    if not os.path.exists(normalized):
      raise ValueError(f"list source path does not exist: {normalized}")

    if os.path.isfile(normalized) and normalized.endswith(".amcl.st"):
      if normalized in active_lists:
        raise ValueError(f"aml include cycle detected: {normalized}")
      next_active_lists = set(active_lists)
      next_active_lists.add(normalized)
      for target in _read_aml_targets(normalized):
        extend_from(target, active_lists=next_active_lists)
      return

    expanded.append(normalized)

  for path in paths:
    extend_from(path)

  return expanded


def _resolve_open_targets(source, active_lists=None):
  if active_lists is None:
    active_lists = set()

  if not os.path.exists(source):
    raise ValueError(f"open path does not exist: {source}")

  if _is_container_path(source):
    target = _resolve_container_open_target(source)
    print(f"resolved container: {source} -> {target}")
    return [target]

  if os.path.isfile(source) and source.endswith(".amcl.st"):
    normalized = os.path.normpath(os.path.abspath(source))
    if normalized in active_lists:
      raise ValueError(f"aml include cycle detected: {normalized}")
    print(f"resolving list: {normalized}")
    targets = []
    next_active_lists = set(active_lists)
    next_active_lists.add(normalized)
    for target in _read_aml_targets(normalized):
      targets.extend(_resolve_open_targets(target, active_lists=next_active_lists))
    return targets

  print(f"resolved path: {source}")
  return [source]


def _goto_target_for_path(source):
  normalized = os.path.normpath(os.path.abspath(source))
  if _is_container_path(normalized):
    return normalized
  if os.path.isdir(normalized):
    return normalized
  if os.path.isfile(normalized):
    return os.path.dirname(normalized)
  raise ValueError(f"goto path does not exist: {source}")


def _resolve_goto_targets(source, active_lists=None):
  if active_lists is None:
    active_lists = set()

  if not os.path.exists(source):
    raise ValueError(f"goto path does not exist: {source}")

  if os.path.isfile(source) and source.endswith(".amcl.st"):
    normalized = os.path.normpath(os.path.abspath(source))
    if normalized in active_lists:
      raise ValueError(f"aml include cycle detected: {normalized}")
    print(f"resolving list: {normalized}")
    targets = []
    next_active_lists = set(active_lists)
    next_active_lists.add(normalized)
    for target in _read_aml_targets(normalized):
      targets.extend(_resolve_goto_targets(target, active_lists=next_active_lists))
    return targets

  target = _goto_target_for_path(source)
  print(f"resolved goto: {source} -> {target}")
  return [target]


def _find_enclosing_container(path):
  current = os.path.normpath(os.path.abspath(path))
  if _is_container_path(current):
    return current

  while True:
    parent = os.path.dirname(current)
    if parent == current:
      return None
    if _is_container_path(parent):
      return parent
    current = parent


def _metadata_editor_binary():
  config_path = os.path.expanduser("~/.config/amc/config.json")
  if not os.path.isfile(config_path):
    raise ValueError(f"amc config does not exist: {config_path}")

  with open(config_path) as f:
    config = json.load(f)

  editor = config.get("metadata-editor")
  if not isinstance(editor, str) or not editor.strip():
    raise ValueError(f"config field metadata-editor must be a non-empty string: {config_path}")
  if any(ch.isspace() for ch in editor):
    raise ValueError("config field metadata-editor must be only the editor binary (no arguments)")
  return editor


def _metadata_container_path(source):
  container_path = _find_enclosing_container(source)
  if container_path is None:
    raise ValueError(f"path is not a .amc container and is not inside one: {source}")
  return container_path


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


def _sanitize_target(target, sanitize_name=False, sanitize_path=False):
  if sanitize_path:
    return sanitize_filename(target)
  if sanitize_name:
    parent = os.path.dirname(target)
    name = os.path.basename(target)
    sanitized_name = sanitize_filename(name)
    if parent:
      return os.path.join(parent, sanitized_name)
    return sanitized_name
  return target


def _rename_container_target(path, new_name, keep_extension=False, overwrite=False, commit=True, sanitize_name=False, sanitize_path=False):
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
  new_name = _sanitize_target(new_name, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  target = os.path.join(container_path, new_name)
  if os.path.normpath(target) == os.path.normpath(source):
    print(f"warning: rename target is unchanged: {source}")
    return
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target file already exists: {target}")

  print(f"renaming {source} to {target}")
  if not commit:
    return

  if os.path.exists(target):
    os.remove(target)
  os.rename(source, target)

  state = _read_container_state(container_path)
  original_name = state["original-name"]
  _write_container_state_values(container_path, new_name, original_name, commit=True, verbose=False)


def _rename_file_in_container(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False):
  source_path = os.path.abspath(source)
  container_path = _container_path_from_target(source_path, "--rename")
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")
  if os.path.basename(source_path).startswith("#"):
    raise ValueError(f"cannot rename state file: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if os.path.dirname(target) == "":
    target = os.path.join(container_path, target)
  target = os.path.abspath(target)
  if os.path.dirname(target) != container_path:
    raise ValueError("--rename target resolves outside the current container; target patterns may only rename the filename inside that container")
  if os.path.normpath(target) == os.path.normpath(source_path):
    print(f"warning: rename target is unchanged: {display_source if display_source is not None else source}")
    return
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


def _regex_subject(path, match_name=False):
  return os.path.basename(path) if match_name else path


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

    if getattr(args, "directories_only", False):
      return
    match = source_pattern.match(_regex_subject(path, match_name=args.match_name))
    if not match:
      return

    target = _rename_target_name(path, match.expand(target_pattern), keep_extension=args.base)
    display_target = target if os.path.dirname(target) else os.path.join(os.path.dirname(path), target)
    _rename_file_in_container(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path)

  handle_file_tree(root_path, handle_leaf=do)


def _set_container_meta(path, key, value, commit=True):
  container_path = _container_path_from_target(path, "--set-meta")
  entries = _read_container_state_entries(container_path)
  entries = _state_entries_with_update(entries, key, value)
  print(f"setting meta {key} on {container_path}")
  _write_container_state_entries(container_path, entries, commit=commit, verbose=False)


def _recursive_containerize(args):
  root_path = args.directory if args.directory else "."
  patterns = [re.compile(pattern) for pattern in args.files]

  def do(path):
    parts = path.split(os.sep)
    if any(part.endswith(".amc") for part in parts):
      return
    for pattern in patterns:
      if getattr(args, "directories_only", False):
        return
      if pattern.match(_regex_subject(path, match_name=args.match_name)):
        source = path
        parent = args.directory if args.directory else os.path.dirname(source)
        prefix = "containerizing" if args.commit else "NOT containerizing"
        _containerize_files([source], parent, commit=args.commit, verbose=False, action_label=prefix)
        break

  handle_file_tree(root_path, handle_leaf=do)
def containerize(args):
  commit = args.commit and not args.dry_run
  if getattr(args, "directories_only", False) and getattr(args, "files_only", False):
    raise ValueError("--directories-only and --files-only cannot be used together")

  if args.rename is not None:
    if args.set_meta is not None:
      raise ValueError("--rename cannot be used together with --set-meta")
    if args.recursive:
      if args.files:
        raise ValueError("positional files cannot be used together with --rename --recursive")
      args.commit = commit
      _recursive_rename(args)
      return
    if args.files:
      raise ValueError("positional files cannot be used together with --rename")
    _rename_container_target(args.rename[0], args.rename[1], keep_extension=args.base, overwrite=args.overwrite, commit=commit, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path)
    return

  if args.set_meta is not None:
    if args.recursive:
      raise ValueError("--set-meta cannot be used together with --recursive")
    if len(args.files) != 1:
      raise ValueError("--set-meta requires exactly one target path")
    _set_container_meta(args.files[0], args.set_meta[0], args.set_meta[1], commit=commit)
    return

  if args.recursive:
    if not args.files:
      raise ValueError("containerize --recursive requires at least one pattern")
    args.commit = commit
    _recursive_containerize(args)
    return

  if not args.files:
    raise ValueError("containerize requires at least one file")

  sources = [os.path.normpath(os.path.abspath(path)) for path in args.files]
  if len(sources) == 1 and _is_container_path(sources[0]):
    target = _resolve_container_open_target(sources[0])
    print(f"opening: {target}")
    if commit:
      subprocess.run(["xdg-open", target], check=True)
    return

  parent = os.path.abspath(args.directory) if args.directory else _common_parent(sources)
  prefix = "containerizing" if commit else "NOT containerizing"
  _containerize_files(sources, parent, commit=commit, verbose=False, action_label=prefix)


def open_paths(args):
  open_string_paths(args.paths)


def open_string_paths(paths):
  for path in paths:
    source = resolve_path(path)
    for target in _resolve_open_targets(source):
      _open_path(target)


def goto_paths(args):
  goto_string_paths(args.paths)


def goto_string_paths(paths):
  seen = set()
  for path in paths:
    source = resolve_path(path)
    for target in _resolve_goto_targets(source):
      normalized = os.path.normpath(os.path.abspath(target))
      if normalized in seen:
        continue
      seen.add(normalized)
      _open_path(target)


def create_list(args):
  if args.absolute and args.semi_rooted:
    raise ValueError("--absolute and --semi-rooted cannot be used together")

  resolved_paths = [resolve_path(path) for path in args.paths]
  for path in resolved_paths:
    if not os.path.exists(path):
      raise ValueError(f"list source path does not exist: {path}")

  if args.combine:
    sources = _combined_sources(resolved_paths)
  else:
    sources = resolved_paths

  output_path = _create_list_output_path(resolved_paths, directory=args.directory, list_path=args.list_path)
  if os.path.exists(output_path):
    raise ValueError(f"list output already exists: {output_path}")

  list_dir = os.path.dirname(output_path)
  entries = [_aml_entry_for_path(list_dir, path, absolute=args.absolute, semi_rooted=args.semi_rooted) for path in sources]
  print(f"creating list: {output_path}")
  with open(output_path, "w") as f:
    for entry in entries:
      f.write(f"{entry}\n")


def open_metadata_editor(args):
  source = resolve_path(args.path)
  if not os.path.exists(source):
    raise ValueError(f"open-metadata-editor path does not exist: {source}")

  container_path = _metadata_container_path(source)
  editor = _metadata_editor_binary()
  print(f"opening metadata editor: {editor} {container_path}")
  subprocess.run([editor, container_path], check=True)
