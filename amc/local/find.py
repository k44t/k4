import os
import re


def add_command(subparsers, path_recursive_parent=None, recursive_container_match_parent=None):
  parents = []
  if path_recursive_parent is not None:
    parents.append(path_recursive_parent)
  if recursive_container_match_parent is not None:
    parents.append(recursive_container_match_parent)
  cmd = subparsers.add_parser(
    "find",
    parents=parents,
    help="find paths by recursive regex",
    description="Find paths by recursive regex and print each match.",
  )
  cmd.add_argument("patterns", nargs="+", help="one or more Python regex patterns")
  cmd.set_defaults(func=find)


def _is_container_dir(path):
  normalized = os.path.normpath(path)
  return os.path.isdir(normalized) and (normalized.endswith(".amc") or os.path.isfile(os.path.join(normalized, "#amc.st")))


def _iter_container_content_files(container_path, include_meta=False):
  for current_root, _, filenames in os.walk(container_path):
    for filename in filenames:
      if filename == "#amc.st":
        continue
      if filename.startswith("#") and not include_meta:
        continue
      yield os.path.join(current_root, filename)


def _iter_candidates(root_path, include_containers=True, include_files=True, include_container_content=False, include_container_meta=False, treat_containers_as_normal_directories=False):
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


def _regex_subject(path, match_name=False):
  return os.path.basename(path) if match_name else path


def _kind_is_directory(kind):
  return kind == "container"


def _should_include_kind(kind, directories_only=False, files_only=False):
  if directories_only:
    return _kind_is_directory(kind)
  if files_only:
    return not _kind_is_directory(kind)
  return True


def find(args):
  if not args.recursive:
    raise ValueError("find requires --recursive")

  if args.container_only and args.container_content_only:
    raise ValueError("--container-only and --container-content-only cannot be used together")
  if args.container_meta and not (args.container_content or args.container_content_only):
    raise ValueError("--container-meta requires --container-content or --container-content-only")
  if args.treat_containers_as_normal_directories and (args.container_content or args.container_meta or args.container_content_only or args.container_only):
    raise ValueError("--treat-containers-as-normal-directories cannot be used with --container-content, --container-meta, --container-content-only, or --container-only")
  if args.directories_only and args.files_only:
    raise ValueError("--directories-only and --files-only cannot be used together")

  root_path = args.directory if args.directory else "."
  patterns = [re.compile(pattern) for pattern in args.patterns]

  include_containers = not args.treat_containers_as_normal_directories
  include_files = True
  include_container_content = False
  include_container_meta = args.container_meta

  if args.container_only:
    include_files = False
  elif args.container_content_only:
    include_containers = False
    include_files = False
    include_container_content = True
  elif args.container_content:
    include_container_content = True

  candidates = list(_iter_candidates(root_path, include_containers=include_containers, include_files=include_files, include_container_content=include_container_content, include_container_meta=include_container_meta, treat_containers_as_normal_directories=args.treat_containers_as_normal_directories))
  candidates.sort(key=lambda item: len(os.path.normpath(item[0])), reverse=True)
  for path, kind in candidates:
    if not _should_include_kind(kind, directories_only=args.directories_only, files_only=args.files_only):
      continue
    subject = _regex_subject(path, match_name=args.match_name)
    if any(pattern.match(subject) for pattern in patterns):
      print(path)
