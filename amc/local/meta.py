import os
import re


def add_command(subparsers, path_recursive_parent=None):
  parents = [path_recursive_parent] if path_recursive_parent is not None else []
  cmd = subparsers.add_parser(
    "meta",
    parents=parents,
    help="set metadata key/value files in .amc containers",
    description="Set metadata entries in `#<name>.st` files inside `.amc` containers. Use --set NAME KEY VALUE multiple times. Without --recursive, positional values are paths to containers (or paths inside containers). With --recursive, provide exactly one regex pattern matched against discovered paths.",
  )
  cmd.add_argument("--set", dest="sets", nargs=3, action="append", metavar=("NAME", "KEY", "VALUE"), required=True, help="set `KEY:: VALUE` inside `#NAME.st` for matched containers; may be passed multiple times")
  cmd.add_argument("values", nargs="+", help="without --recursive: one or more container paths (or paths inside containers); with --recursive: exactly one Python regex pattern")
  cmd.set_defaults(func=meta)


def _is_container_dir(path):
  normalized = os.path.normpath(path)
  return os.path.isdir(normalized) and (normalized.endswith(".amc") or os.path.isfile(os.path.join(normalized, "#amc.st")))


def _container_for_path(path):
  current = os.path.abspath(path)
  if _is_container_dir(current):
    return current
  if not os.path.exists(current):
    raise ValueError(f"path does not exist: {current}")
  if os.path.isfile(current):
    current = os.path.dirname(current)
  while True:
    if _is_container_dir(current):
      return current
    parent = os.path.dirname(current)
    if parent == current:
      raise ValueError(f"path is not in an .amc container: {path}")
    current = parent


def _normalize_meta_file_name(name):
  raw = name.strip()
  if raw == "":
    raise ValueError("meta file name must not be empty")
  if os.path.basename(raw) != raw:
    raise ValueError(f"meta file name must be a single path component: {name}")
  if raw.startswith("#"):
    file_name = raw
  else:
    file_name = f"#{raw}"
  if not file_name.endswith(".st"):
    file_name = f"{file_name}.st"
  if file_name == "#amc.st":
    raise ValueError("meta command cannot write #amc.st")
  return file_name


def _read_meta_entries(path):
  entries = []
  if not os.path.isfile(path):
    return entries
  with open(path) as f:
    for line in f:
      line = line.strip()
      if "::" not in line:
        continue
      key, value = line.split("::", 1)
      entries.append((_normalize_meta_key(key), value.strip()))
  return entries


def _normalize_meta_key(key):
  normalized = key.strip()
  while normalized.endswith("::"):
    normalized = normalized[:-2].rstrip()
  if normalized == "":
    raise ValueError("meta key must not be empty")
  if "::" in normalized:
    raise ValueError(f"meta key must not contain `::`: {key}")
  return normalized


def _write_meta_entries(path, entries):
  with open(path, "w") as f:
    for key, value in entries:
      f.write(f"{key}:: {value}\n")


def _set_entry(entries, key, value):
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


def _apply_sets_to_container(container_path, sets):
  for meta_name, key, value in sets:
    file_name = _normalize_meta_file_name(meta_name)
    normalized_key = _normalize_meta_key(key)
    target_path = os.path.join(container_path, file_name)
    entries = _read_meta_entries(target_path)
    entries = _set_entry(entries, normalized_key, value)
    print(f"setting meta: {container_path}/{file_name}: {normalized_key}:: {value}")
    _write_meta_entries(target_path, entries)


def _iter_recursive_paths(root_path):
  if os.path.exists(root_path):
    yield root_path
  for current_root, dirnames, filenames in os.walk(root_path):
    for dirname in dirnames:
      yield os.path.join(current_root, dirname)
    for filename in filenames:
      yield os.path.join(current_root, filename)


def _regex_subject(path, match_name=False):
  return os.path.basename(path) if match_name else path


def meta(args):
  if args.recursive:
    if args.directories_only and args.files_only:
      raise ValueError("--directories-only and --files-only cannot be used together")
    if len(args.values) != 1:
      raise ValueError("meta --recursive requires exactly one regex pattern")
    pattern = re.compile(args.values[0])
    root_path = args.directory if args.directory else "."
    containers = []
    seen = set()
    for path in _iter_recursive_paths(root_path):
      is_directory = os.path.isdir(path)
      if args.directories_only and not is_directory:
        continue
      if args.files_only and is_directory:
        continue

      if not pattern.match(_regex_subject(path, match_name=args.match_name)):
        continue
      try:
        container_path = _container_for_path(path)
      except ValueError:
        continue
      if container_path in seen:
        continue
      seen.add(container_path)
      containers.append(container_path)
    for container_path in containers:
      _apply_sets_to_container(container_path, args.sets)
    return

  if args.directory is not None:
    raise ValueError("--directory can only be used together with --recursive")
  containers = [_container_for_path(path) for path in args.values]
  for container_path in containers:
    _apply_sets_to_container(container_path, args.sets)
