
import os
import re
import shutil
import subprocess

from kpyutils.files import sanitize_filename
from ..util import make_uuidv7


def add_command(subparsers, path_recursive_parent=None, recursive_container_match_parent=None):
  parents = []
  if path_recursive_parent is not None:
    parents.append(path_recursive_parent)
  if recursive_container_match_parent is not None:
    parents.append(recursive_container_match_parent)
  cmd = subparsers.add_parser(
    "rename",
    parents=parents,
    help="rename selected paths or recursively by regex",
    description="Without --recursive, open a GUI rename prompt for the given positional paths and apply the entered rename rules to those exact paths. With --recursive, positional values are SOURCE and TARGET regex patterns; SOURCE is matched against each discovered path and TARGET is expanded with Python re.Match.expand() syntax, so backreferences such as `\\1` or `\\g<name>` may be used. Without --directory, recursive paths start with `./`. With --directory, matching and printed paths start with that directory path. By default, recursive mode matches container directories and regular files outside containers, but not files within containers. Use --container-content to include files within containers, --container-meta to allow matching `#...` metadata files within containers, --container-content-only to match only files within containers, or --container-only to match only container directories. By default, TARGET is treated as a replacement name in the source parent directory; use --full-path to treat TARGET as a path and allow moving results.",
  )
  cmd.add_argument("--gui", dest="command_gui", action="store_true", help="allow GUI interactions for this command (required when a GUI prompt is shown)")
  cmd.add_argument("--exclude-extension", action="store_true", help="with --recursive, exclude the matched item extension from SOURCE matching and TARGET expansion, then append the original extension to the resulting target basename")
  cmd.add_argument("--full-path", action="store_true", help="treat replacement targets as paths, allowing moves; parent directories are created as needed")
  cmd.add_argument("--commit", action="store_true", help="actually rename matching paths; without it, the command is dry-run and prints `NOT renaming ...`")
  cmd.add_argument("--synchronize-main", action="store_true", help="when renaming a container directory, also rename its `main::` file to exactly the container basename (without `.amc`). With --recursive, if TARGET is omitted or empty, only main-file synchronization is performed for matched containers (no container rename).")
  cmd.add_argument("--rename-to-original", action="store_true", help="with --recursive, rename matched containers to the `original-name::` value from `#amc.st` (using `.amc` suffix). This mode requires SOURCE only (no TARGET pattern).")
  cmd.add_argument("--overwrite", action="store_true", help="allow an existing target path to be replaced; otherwise rename errors on existing targets")
  cmd.add_argument("--sanitize-name", action="store_true", help="sanitize only the resulting filename by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`)")
  cmd.add_argument("--sanitize-path", action="store_true", help="sanitize the full resulting target string before path handling by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`). Valid only together with --full-path")
  cmd.add_argument("values", nargs="*", help="without --recursive: one or more exact paths to rename via GUI prompt; with --recursive: SOURCE and TARGET patterns (or only SOURCE with --synchronize-main/--rename-to-original mode)")
  cmd.set_defaults(func=rename)


def _rename_target_name(source, new_name, exclude_extension=False):
  if not exclude_extension:
    return new_name
  _, ext = os.path.splitext(source)
  if ext and os.path.basename(new_name).endswith(ext):
    return new_name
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


def _contains_path_parts(name):
  if "/" in name or "\\" in name:
    return True
  return os.path.basename(name) != name


def _normalize_name_target(target):
  stripped = target.rstrip("/\\")
  if stripped != "":
    return stripped
  return target


def _regex_subject(path, match_name=False, exclude_extension=False):
  subject = os.path.basename(path) if match_name else path
  if not exclude_extension:
    return subject

  base_name = os.path.basename(path)
  stem, ext = os.path.splitext(base_name)
  if ext == "":
    return subject

  if match_name:
    return stem

  subject_dir = os.path.dirname(subject)
  if subject_dir in ("", "."):
    return stem
  return os.path.join(subject_dir, stem)


def _kind_is_directory(kind):
  return kind == "container"


def _should_include_kind(kind, directories_only=False, files_only=False):
  if directories_only and files_only:
    return False
  if directories_only:
    return _kind_is_directory(kind)
  if files_only:
    return not _kind_is_directory(kind)
  return True


def _rename_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False, allow_full_path=False):
  source_path = os.path.abspath(source)
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if not allow_full_path:
    target = _normalize_name_target(target)
    if _contains_path_parts(target):
      raise ValueError("target must be a name without path separators unless --full-path is used")
    target = os.path.join(os.path.dirname(source_path), target)
  elif os.path.dirname(target) == "":
    target = os.path.join(os.path.dirname(source_path), target)
  target = os.path.abspath(target)
  if os.path.normpath(target) == os.path.normpath(source_path):
    print(f"warning: rename target is unchanged: {display_source if display_source is not None else source}")
    return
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

  parent_dir = os.path.dirname(target)
  if parent_dir and not os.path.exists(parent_dir):
    os.makedirs(parent_dir, exist_ok=True)

  if os.path.exists(target):
    os.remove(target)
  os.rename(source_path, target)


def _rename_directory_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False, allow_full_path=False):
  source_path = os.path.abspath(source)
  if not os.path.isdir(source_path):
    raise ValueError(f"source path is not a directory: {source_path}")
  if _is_container_dir(source_path):
    raise ValueError(f"source path is a container, not a plain directory: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if not allow_full_path:
    target = _normalize_name_target(target)
    if _contains_path_parts(target):
      raise ValueError("target must be a name without path separators unless --full-path is used")
    target = os.path.join(os.path.dirname(source_path), target)
  elif os.path.dirname(target) == "":
    target = os.path.join(os.path.dirname(source_path), target)
  target = os.path.abspath(target)
  if os.path.normpath(target) == os.path.normpath(source_path):
    print(f"warning: rename target is unchanged: {display_source if display_source is not None else source}")
    return
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target path already exists: {target}")

  if display_source is None:
    display_source = source
  if display_target is None:
    display_target = target

  action = "renaming" if commit else "NOT renaming"
  print(f"{action}: {display_source} --> {display_target}")
  if not commit:
    return

  parent_dir = os.path.dirname(target)
  if parent_dir and not os.path.exists(parent_dir):
    os.makedirs(parent_dir, exist_ok=True)

  if os.path.exists(target):
    if os.path.isdir(target):
      shutil.rmtree(target)
    else:
      os.remove(target)
  os.rename(source_path, target)


def _is_container_dir(path):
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


def _write_container_state_entries(container_path, entries):
  state_path = os.path.join(container_path, "#amc.st")
  has_uuidv7 = any(key == "uuidv7" for key, _ in entries)
  if not has_uuidv7:
    entries = [("uuidv7", make_uuidv7()), *entries]
  with open(state_path, "w") as f:
    for key, value in entries:
      f.write(f"{key}:: {value}\n")


def _update_container_main_entry(container_path, new_main):
  entries = _read_container_state_entries(container_path)
  updated = []
  replaced = False
  for key, value in entries:
    if key == "main":
      if not replaced:
        updated.append(("main", new_main))
        replaced = True
    else:
      updated.append((key, value))
  if not replaced:
    updated.append(("main", new_main))
  _write_container_state_entries(container_path, updated)


def _container_original_name(container_path):
  entries = _read_container_state_entries(container_path)
  for key, value in entries:
    if key == "original-name":
      original = value.strip()
      if original == "":
        raise ValueError(f"container original-name must not be empty: {container_path}")
      if os.path.basename(original) != original:
        raise ValueError(f"container original-name must be a single path component: {container_path}: {original}")
      return original
  raise ValueError(f"container is missing original-name in #amc.st: {container_path}")


def _container_target_name_from_original(container_path):
  original_name = _container_original_name(container_path)
  if original_name.endswith(".amc"):
    return original_name
  return f"{original_name}.amc"


def _maybe_rename_container_main_file(container_path, old_container_name, new_container_name, commit=True, overwrite=False, synchronize_main=False):
  entries = _read_container_state_entries(container_path)
  main_value = None
  for key, value in entries:
    if key == "main":
      main_value = value
      break

  if not main_value or main_value == ".":
    return

  new_container_stem, _ = os.path.splitext(new_container_name)

  main_dir = os.path.dirname(main_value)
  main_name = os.path.basename(main_value)
  main_stem, main_ext = os.path.splitext(main_name)
  if not synchronize_main:
    old_container_stem, _ = os.path.splitext(old_container_name)
    if main_stem != old_container_stem:
      return

  if synchronize_main:
    new_main_name = new_container_stem
  else:
    new_main_name = f"{new_container_stem}{main_ext}"
  new_main_value = os.path.join(main_dir, new_main_name) if main_dir else new_main_name
  source_main = os.path.join(container_path, main_value)
  target_main = os.path.join(container_path, new_main_value)

  if os.path.normpath(source_main) == os.path.normpath(target_main):
    return

  if commit:
    if not os.path.exists(source_main):
      if synchronize_main:
        raise ValueError(f"main file is missing and cannot be synchronized: {source_main}")
      return
    if os.path.exists(target_main) and not overwrite:
      raise ValueError(f"target file already exists: {target_main}")

  action = "renaming" if commit else "NOT renaming"
  print(f"{action} [main]: {os.path.basename(main_value)} --> {os.path.basename(new_main_value)}")
  if not commit:
    return

  if os.path.exists(target_main):
    if os.path.isdir(target_main):
      shutil.rmtree(target_main)
    else:
      os.remove(target_main)
  os.rename(source_main, target_main)
  _update_container_main_entry(container_path, new_main_value)


def _rename_container_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False, allow_full_path=False, synchronize_main=False):
  source_path = os.path.abspath(source)
  if not _is_container_dir(source_path):
    raise ValueError(f"source path is not a container: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if not allow_full_path:
    target = _normalize_name_target(target)
    if _contains_path_parts(target):
      raise ValueError("target must be a name without path separators unless --full-path is used")
    target = os.path.join(os.path.dirname(source_path), target)
  elif os.path.dirname(target) == "":
    target = os.path.join(os.path.dirname(source_path), target)
  target = os.path.abspath(target)
  if os.path.normpath(target) == os.path.normpath(source_path):
    print(f"warning: rename target is unchanged: {display_source if display_source is not None else source}")
    return
  if os.path.exists(target) and not overwrite:
    raise ValueError(f"target path already exists: {target}")

  if display_source is None:
    display_source = source
  if display_target is None:
    display_target = target

  action = "renaming" if commit else "NOT renaming"
  print(f"{action}: {display_source} --> {display_target}")

  old_container_name = os.path.basename(source_path)
  new_container_name = os.path.basename(target)
  if not commit:
    _maybe_rename_container_main_file(source_path, old_container_name, new_container_name, commit=False, overwrite=overwrite, synchronize_main=synchronize_main)
    return

  parent_dir = os.path.dirname(target)
  if parent_dir and not os.path.exists(parent_dir):
    os.makedirs(parent_dir, exist_ok=True)

  if os.path.exists(target):
    if os.path.isdir(target):
      shutil.rmtree(target)
    else:
      os.remove(target)

  os.rename(source_path, target)
  _maybe_rename_container_main_file(target, old_container_name, new_container_name, commit=True, overwrite=overwrite, synchronize_main=synchronize_main)


def _synchronize_container_main_path(path, commit=True, overwrite=False):
  container_path = os.path.abspath(path)
  if not _is_container_dir(container_path):
    raise ValueError(f"source path is not a container: {container_path}")
  container_name = os.path.basename(container_path)
  _maybe_rename_container_main_file(container_path, container_name, container_name, commit=commit, overwrite=overwrite, synchronize_main=True)


def _container_root_for_path(path):
  current = os.path.abspath(path)
  if os.path.isfile(current):
    current = os.path.dirname(current)
  while True:
    if _is_container_dir(current):
      return current
    parent = os.path.dirname(current)
    if parent == current:
      return None
    current = parent


def _container_main_value(container_path):
  entries = _read_container_state_entries(container_path)
  for key, value in entries:
    if key == "main":
      return value
  return None


def _rename_container_content_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False, allow_meta=False, allow_full_path=False):
  source_path = os.path.abspath(source)
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")

  container_path = _container_root_for_path(source_path)
  if container_path is None:
    raise ValueError(f"source path is not within a container: {source_path}")

  relative_source = os.path.relpath(source_path, container_path)
  source_name = os.path.basename(source_path)
  if relative_source == "#amc.st":
    raise ValueError("cannot rename #amc.st")
  if source_name.startswith("#") and not allow_meta:
    raise ValueError(f"container metadata files are excluded without --container-meta: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if not allow_full_path:
    target = _normalize_name_target(target)
    if _contains_path_parts(target):
      raise ValueError("target must be a name without path separators unless --full-path is used")
    target = os.path.join(os.path.dirname(source_path), target)
  elif os.path.dirname(target) == "":
    target = os.path.join(os.path.dirname(source_path), target)
  target = os.path.abspath(target)

  if os.path.commonpath([container_path, target]) != os.path.normpath(container_path):
    raise ValueError("rename target resolves outside the current container")

  relative_target = os.path.relpath(target, container_path)
  target_name = os.path.basename(target)
  if relative_target == "#amc.st":
    raise ValueError("cannot rename to #amc.st")
  if target_name.startswith("#") and not allow_meta:
    raise ValueError(f"container metadata files are excluded without --container-meta: {target}")

  if os.path.normpath(target) == os.path.normpath(source_path):
    print(f"warning: rename target is unchanged: {display_source if display_source is not None else source}")
    return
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

  parent_dir = os.path.dirname(target)
  if parent_dir and not os.path.exists(parent_dir):
    os.makedirs(parent_dir, exist_ok=True)

  if os.path.exists(target):
    if os.path.isdir(target):
      shutil.rmtree(target)
    else:
      os.remove(target)

  old_main_value = _container_main_value(container_path)
  os.rename(source_path, target)
  if old_main_value and old_main_value != "." and os.path.normpath(old_main_value) == os.path.normpath(relative_source):
    _update_container_main_entry(container_path, relative_target)


def _iter_container_content_files(container_path, include_meta=False):
  for current_root, _, filenames in os.walk(container_path):
    for filename in filenames:
      if filename == "#amc.st":
        continue
      if filename.startswith("#") and not include_meta:
        continue
      yield os.path.join(current_root, filename)


def _iter_rename_candidates(root_path, include_containers=True, include_files=True, include_container_content=False, include_container_meta=False, treat_containers_as_normal_directories=False):
  if treat_containers_as_normal_directories:
    for current_root, _, filenames in os.walk(root_path):
      if include_files:
        for filename in filenames:
          yield os.path.join(current_root, filename), "file"
    return

  if _is_container_dir(root_path):
    if include_containers:
      yield root_path, "container"
    if include_container_content:
      for path in _iter_container_content_files(root_path, include_meta=include_container_meta):
        yield path, "container_file"
    return

  for current_root, dirnames, filenames in os.walk(root_path):
    container_dirs = []
    for dirname in list(dirnames):
      path = os.path.join(current_root, dirname)
      if _is_container_dir(path):
        container_dirs.append(path)
        dirnames.remove(dirname)

    if include_containers:
      for path in container_dirs:
        yield path, "container"

    if include_container_content:
      for container_dir in container_dirs:
        for path in _iter_container_content_files(container_dir, include_meta=include_container_meta):
          yield path, "container_file"

    if include_files:
      for filename in filenames:
        yield os.path.join(current_root, filename), "file"


def _prompt_rename_dialog(paths):
  if shutil.which("yad") is None:
    raise ValueError("yad is not installed")

  count = len(paths)
  current_name = os.path.basename(paths[0]) if count == 1 else ""
  message = f"Rename {count} selected item(s)"

  result = subprocess.run([
    "yad",
    "--form",
    "--title=AMC rename",
    "--button=Commit:0",
    "--button=Cancel:1",
    "--width=760",
    "--columns=1",
    "--focus-field=1",
    f"--text={message}",
    "--separator=\n",
    "--field=New name",
    "--field=Use regex:CHK",
    "--field=Regex pattern",
    current_name,
    "FALSE",
    "",
  ], capture_output=True, text=True)
  if result.returncode != 0:
    stderr = result.stderr.strip()
    if stderr:
      raise ValueError(stderr)
    return None

  values = result.stdout.rstrip("\n").split("\n")
  while len(values) < 3:
    values.append("")
  regex_mode = values[1].strip().lower() in ("yes", "true", "1", "on")
  return values[0], values[2], regex_mode


def _rename_exact_path(path, new_name, commit=True, overwrite=False, sanitize_name=False, sanitize_path=False, allow_full_path=False, treat_containers_as_normal_directories=False, synchronize_main=False):
  if _is_container_dir(path) and not treat_containers_as_normal_directories:
    _rename_container_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path, allow_full_path=allow_full_path, synchronize_main=synchronize_main)
    return
  if os.path.isfile(path):
    if (not treat_containers_as_normal_directories) and _container_root_for_path(path) is not None:
      _rename_container_content_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path, allow_meta=True, allow_full_path=allow_full_path)
      return
    _rename_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path, allow_full_path=allow_full_path)
    return
  if os.path.isdir(path):
    _rename_directory_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path, allow_full_path=allow_full_path)
    return
  raise ValueError(f"path does not exist: {path}")


def _rename_prompt_paths(paths, args):
  if not paths:
    raise ValueError("rename requires at least one path when --recursive is not used")

  data = _prompt_rename_dialog(paths)
  if data is None:
    return 0

  replacement, pattern, regex_mode = data
  replacement = replacement.strip()
  if replacement == "":
    raise ValueError("Replacement/new name must not be empty.")
  if not regex_mode and len(paths) != 1:
    raise ValueError("Non-regex mode requires exactly one selected path.")

  compiled = None
  if regex_mode:
    if pattern == "":
      raise ValueError("Regex mode requires a match pattern.")
    compiled = re.compile(pattern)

  for path in paths:
    current_name = os.path.basename(path)
    if regex_mode:
      if not compiled.search(current_name):
        continue
      new_name = compiled.sub(replacement, current_name)
    else:
      new_name = replacement

    if new_name == "" or new_name == current_name:
      continue

    _rename_exact_path(path, new_name, commit=args.commit, overwrite=args.overwrite, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path, allow_full_path=args.full_path, treat_containers_as_normal_directories=args.treat_containers_as_normal_directories, synchronize_main=args.synchronize_main)
  return 0


def rename(args):
  gui_enabled = bool(getattr(args, "gui", False) or getattr(args, "command_gui", False))
  if args.sanitize_path and not args.full_path:
    raise ValueError("--sanitize-path can only be used together with --full-path")

  if not args.recursive:
    if args.directory is not None:
      raise ValueError("--directory can only be used together with --recursive")
    if not gui_enabled:
      raise ValueError("rename without --recursive requires --gui")
    return _rename_prompt_paths(args.values, args)

  sync_only = False
  rename_to_original_mode = False
  if args.rename_to_original:
    if len(args.values) != 1:
      raise ValueError("--rename-to-original requires SOURCE only (no TARGET pattern)")
    source = args.values[0]
    target_pattern = None
    rename_to_original_mode = True
  elif args.synchronize_main and len(args.values) == 1:
    source = args.values[0]
    target_pattern = None
    sync_only = True
  elif len(args.values) == 2:
    source = args.values[0]
    target_pattern = args.values[1]
    if args.synchronize_main and target_pattern == "":
      sync_only = True
  else:
    raise ValueError("--recursive requires SOURCE and TARGET positional arguments (or only SOURCE with --synchronize-main/--rename-to-original)")

  if args.container_only and args.container_content_only:
    raise ValueError("--container-only and --container-content-only cannot be used together")
  if args.container_meta and not (args.container_content or args.container_content_only):
    raise ValueError("--container-meta requires --container-content or --container-content-only")
  if args.treat_containers_as_normal_directories and (args.container_content or args.container_meta or args.container_content_only or args.container_only):
    raise ValueError("--treat-containers-as-normal-directories cannot be used with --container-content, --container-meta, --container-content-only, or --container-only")
  if args.treat_containers_as_normal_directories and args.synchronize_main:
    raise ValueError("--synchronize-main cannot be used with --treat-containers-as-normal-directories")
  if args.treat_containers_as_normal_directories and args.rename_to_original:
    raise ValueError("--rename-to-original cannot be used with --treat-containers-as-normal-directories")
  if args.rename_to_original and (args.container_content or args.container_content_only or args.container_meta):
    raise ValueError("--rename-to-original cannot be used with --container-content, --container-content-only, or --container-meta")
  if args.directories_only and args.files_only:
    raise ValueError("--directories-only and --files-only cannot be used together")

  root_path = args.directory if args.directory else "."
  source_pattern = re.compile(source)

  include_containers = not args.treat_containers_as_normal_directories
  include_files = True
  include_container_content = False
  include_container_meta = args.container_meta

  if rename_to_original_mode:
    include_containers = True
    include_files = False
  elif args.container_only:
    include_files = False
  elif args.container_content_only:
    include_containers = False
    include_files = False
    include_container_content = True
  elif args.container_content:
    include_container_content = True

  def do(path, kind):
    if not _should_include_kind(kind, directories_only=args.directories_only, files_only=args.files_only):
      return

    match = source_pattern.match(_regex_subject(path, match_name=args.match_name, exclude_extension=args.exclude_extension))
    if not match:
      return

    if sync_only:
      if kind == "container":
        _synchronize_container_main_path(path, commit=args.commit, overwrite=args.overwrite)
      return

    if rename_to_original_mode:
      if kind != "container":
        return
      target = _container_target_name_from_original(path)
      display_target = os.path.join(os.path.dirname(path), target)
      _rename_container_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path, allow_full_path=False, synchronize_main=args.synchronize_main)
      return

    expanded_target = match.expand(target_pattern)
    if not args.full_path:
      expanded_target = _normalize_name_target(expanded_target)
    target = _rename_target_name(path, expanded_target, exclude_extension=args.exclude_extension)
    display_target = target if os.path.dirname(target) else os.path.join(os.path.dirname(path), target)
    if kind == "container":
      _rename_container_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path, allow_full_path=args.full_path, synchronize_main=args.synchronize_main)
    elif kind == "container_file":
      _rename_container_content_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path, allow_meta=include_container_meta, allow_full_path=args.full_path)
    else:
      _rename_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path, allow_full_path=args.full_path)

  candidates = list(_iter_rename_candidates(root_path, include_containers=include_containers, include_files=include_files, include_container_content=include_container_content, include_container_meta=include_container_meta, treat_containers_as_normal_directories=args.treat_containers_as_normal_directories))
  candidates.sort(key=lambda item: len(os.path.normpath(item[0])), reverse=True)
  for path, kind in candidates:
    do(path, kind)
