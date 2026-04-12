
import os
import re
import shutil
import subprocess

from kpyutils.files import sanitize_filename
from ..util import make_uuidv7


def add_command(subparsers):
  cmd = subparsers.add_parser(
    "rename",
    help="rename files recursively by regex pattern",
    description="Rename paths recursively by matching a Python regular expression against each discovered path. The target pattern is expanded using Python re.Match.expand() syntax, so backreferences such as `\\1` or `\\g<name>` may be used. Without --directory, paths start with `./`. With --directory, matching and printed paths start with that directory path. Default mode renames files only. With --container, container directories are also match targets and traversal does not descend into container contents. With --container-only, only container directories are match targets.",
  )
  cmd.add_argument("--base", action="store_true", help="replace only the basename and keep the matched path extension (for files, this keeps the file extension; for containers, this keeps the container suffix such as .amc)")
  cmd.add_argument("--directory", help="base directory for recursive traversal and for the path strings matched by the source regex")
  cmd.add_argument("--commit", action="store_true", help="actually rename matching paths; without it, the command is dry-run and prints `NOT renaming ...`")
  cmd.add_argument("--container", action="store_true", help="include container directories as rename candidates. In this mode, traversal does not descend into container contents, so files inside containers are never renamed by this command. Regular files outside containers are still eligible.")
  cmd.add_argument("--container-only", action="store_true", help="implies --container and restricts candidates to container directories only. No regular files are considered.")
  cmd.add_argument("--overwrite", action="store_true", help="allow an existing target path to be replaced; otherwise rename errors on existing targets")
  cmd.add_argument("--prompt", action="store_true", help="show a GUI rename dialog for the provided --path values and perform exact-path renames")
  cmd.add_argument("--path", dest="paths", action="append", default=[], help="with --prompt, a selected path to rename; may be provided multiple times")
  cmd.add_argument("--sanitize-name", action="store_true", help="sanitize only the resulting filename by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`)")
  cmd.add_argument("--sanitize-path", action="store_true", help="sanitize the full resulting target string before path handling by replacing `\\` with `＼` and `/` with `／` and `:` with `꞉` and `*` with `＊` and `?` with `？` and `\"` with `＂` and `<` with `＜` and `>` with `＞` and `|` with `｜`, and removing null characters (using `kpyutils.sanitize_filename` / `kpyutils.unsanitize_filename`)")
  cmd.add_argument("source", nargs="?", help="source Python regular expression matched against the full discovered path")
  cmd.add_argument("target", nargs="?", help="target pattern expanded with Python re.Match.expand() backreferences; a bare name stays in the source path's current parent directory. With --container, matched containers can be renamed. When a container is renamed and its main file stem equals the old container stem, the main file is renamed to the new container stem and #amc.st main:: is updated.")
  cmd.set_defaults(func=rename)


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


def _rename_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False):
  source_path = os.path.abspath(source)
  if not os.path.isfile(source_path):
    raise ValueError(f"source path is not a file: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if os.path.dirname(target) == "":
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

  if os.path.exists(target):
    os.remove(target)
  os.rename(source_path, target)


def _rename_directory_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False):
  source_path = os.path.abspath(source)
  if not os.path.isdir(source_path):
    raise ValueError(f"source path is not a directory: {source_path}")
  if _is_container_dir(source_path):
    raise ValueError(f"source path is a container, not a plain directory: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if os.path.dirname(target) == "":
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


def _maybe_rename_container_main_file(container_path, old_container_name, new_container_name, overwrite=False):
  entries = _read_container_state_entries(container_path)
  main_value = None
  for key, value in entries:
    if key == "main":
      main_value = value
      break

  if not main_value or main_value == ".":
    return

  old_container_stem, _ = os.path.splitext(old_container_name)
  new_container_stem, _ = os.path.splitext(new_container_name)

  main_dir = os.path.dirname(main_value)
  main_name = os.path.basename(main_value)
  main_stem, main_ext = os.path.splitext(main_name)
  if main_stem != old_container_stem:
    return

  new_main_name = f"{new_container_stem}{main_ext}"
  new_main_value = os.path.join(main_dir, new_main_name) if main_dir else new_main_name
  source_main = os.path.join(container_path, main_value)
  target_main = os.path.join(container_path, new_main_value)

  if not os.path.exists(source_main):
    return
  if os.path.normpath(source_main) == os.path.normpath(target_main):
    return
  if os.path.exists(target_main) and not overwrite:
    raise ValueError(f"target file already exists: {target_main}")

  if os.path.exists(target_main):
    os.remove(target_main)
  os.rename(source_main, target_main)
  _update_container_main_entry(container_path, new_main_value)


def _rename_container_path(source, target, commit=True, overwrite=False, display_source=None, display_target=None, sanitize_name=False, sanitize_path=False):
  source_path = os.path.abspath(source)
  if not _is_container_dir(source_path):
    raise ValueError(f"source path is not a container: {source_path}")

  target = _sanitize_target(target, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
  if os.path.dirname(target) == "":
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

  if os.path.exists(target):
    if os.path.isdir(target):
      shutil.rmtree(target)
    else:
      os.remove(target)

  old_container_name = os.path.basename(source_path)
  new_container_name = os.path.basename(target)
  os.rename(source_path, target)
  _maybe_rename_container_main_file(target, old_container_name, new_container_name, overwrite=overwrite)


def _iter_rename_candidates(root_path, include_containers=False, include_files=True):
  if include_containers and _is_container_dir(root_path):
    yield root_path, True
    return

  for current_root, dirnames, filenames in os.walk(root_path):
    container_dirs = []
    if include_containers:
      for dirname in list(dirnames):
        path = os.path.join(current_root, dirname)
        if _is_container_dir(path):
          container_dirs.append(path)
          dirnames.remove(dirname)

    if include_containers:
      for path in container_dirs:
        yield path, True

    if include_files:
      for filename in filenames:
        yield os.path.join(current_root, filename), False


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


def _rename_exact_path(path, new_name, commit=True, overwrite=False, sanitize_name=False, sanitize_path=False):
  if _is_container_dir(path):
    _rename_container_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
    return
  if os.path.isfile(path):
    _rename_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
    return
  if os.path.isdir(path):
    _rename_directory_path(path, new_name, commit=commit, overwrite=overwrite, display_source=path, sanitize_name=sanitize_name, sanitize_path=sanitize_path)
    return
  raise ValueError(f"path does not exist: {path}")


def _rename_prompt_paths(args):
  if args.source is not None or args.target is not None:
    raise ValueError("SOURCE and TARGET cannot be used together with --prompt")
  if not args.paths:
    raise ValueError("--prompt requires at least one --path")

  data = _prompt_rename_dialog(args.paths)
  if data is None:
    return 0

  replacement, pattern, regex_mode = data
  replacement = replacement.strip()
  if replacement == "":
    raise ValueError("Replacement/new name must not be empty.")
  if not regex_mode and len(args.paths) != 1:
    raise ValueError("Non-regex mode requires exactly one selected path.")

  compiled = None
  if regex_mode:
    if pattern == "":
      raise ValueError("Regex mode requires a match pattern.")
    compiled = re.compile(pattern)

  for path in args.paths:
    current_name = os.path.basename(path)
    if regex_mode:
      if not compiled.search(current_name):
        continue
      new_name = compiled.sub(replacement, current_name)
    else:
      new_name = replacement

    if new_name == "" or new_name == current_name:
      continue

    _rename_exact_path(path, new_name, commit=args.commit, overwrite=args.overwrite, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path)
  return 0


def rename(args):
  if args.prompt:
    return _rename_prompt_paths(args)

  if args.source is None or args.target is None:
    raise ValueError("SOURCE and TARGET are required unless --prompt is used")
  if args.paths:
    raise ValueError("--path can only be used together with --prompt")

  if args.container_only:
    args.container = True

  root_path = args.directory if args.directory else "."
  source_pattern = re.compile(args.source)

  include_containers = args.container
  include_files = not args.container_only

  def do(path, is_container):
    match = source_pattern.match(path)
    if not match:
      return

    target = _rename_target_name(path, match.expand(args.target), keep_extension=args.base)
    display_target = target if os.path.dirname(target) else os.path.join(os.path.dirname(path), target)
    if is_container:
      _rename_container_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path)
    else:
      _rename_path(path, target, commit=args.commit, overwrite=args.overwrite, display_source=path, display_target=display_target, sanitize_name=args.sanitize_name, sanitize_path=args.sanitize_path)

  candidates = list(_iter_rename_candidates(root_path, include_containers=include_containers, include_files=include_files))
  candidates.sort(key=lambda item: len(os.path.normpath(item[0])), reverse=True)
  for path, is_container in candidates:
    do(path, is_container)
