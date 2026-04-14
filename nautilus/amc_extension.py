#!/usr/bin/env python3

import subprocess
import urllib.parse
import os
import importlib.util
import shutil
import sys
import threading
import traceback
import tempfile

from gi.repository import GObject, Nautilus, Gtk, Gio, GLib


def _load_amc_accels_class():
  source_dir = os.path.dirname(os.path.realpath(__file__))
  accels_path = os.path.join(source_dir, "amc_accels.py")
  if not os.path.isfile(accels_path):
    return None

  spec = importlib.util.spec_from_file_location("amc_accels_sidecar", accels_path)
  if spec is None or spec.loader is None:
    return None

  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return getattr(module, "AmcAccels", None)


AmcAccels = _load_amc_accels_class()


def _repo_root():
  return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _resolve_command(command):
  if command and command[0] == "amc":
    python_path = os.path.join(_repo_root(), ".venv", "bin", "python")
    if os.path.isfile(python_path):
      return [python_path, "-m", "amc", *command[1:]]
  resolved = shutil.which(command[0])
  if resolved is None:
    return None
  return [resolved, *command[1:]]


class AmcMenuExtension(GObject.GObject, Nautilus.MenuProvider):
  _actions_registered = False
  _selected_paths = []
  _background_path = None

  def __init__(self):
    super().__init__()
    self._register_actions()

  @classmethod
  def _register_actions(cls):
    if cls._actions_registered:
      return

    app = Gtk.Application.get_default()
    if app is None:
      return

    open_action = Gio.SimpleAction.new("amc-open", None)
    open_action.connect("activate", cls._activate_open_action)
    app.add_action(open_action)

    metadata_action = Gio.SimpleAction.new("amc-open-metadata-editor", None)
    metadata_action.connect("activate", cls._activate_open_metadata_editor_action)
    app.add_action(metadata_action)

    trash_action = Gio.SimpleAction.new("amc-trash", None)
    trash_action.connect("activate", cls._activate_trash_action)
    app.add_action(trash_action)

    cls._actions_registered = True

  @classmethod
  def _set_file_context(cls, files):
    paths = []
    for file_info in files:
      path = cls._file_path_from_info(file_info)
      if path is not None:
        paths.append(path)
    cls._selected_paths = paths

  @classmethod
  def _set_background_context(cls, current_folder):
    cls._background_path = cls._file_path_from_info(current_folder)

  @classmethod
  def _current_open_paths(cls):
    if cls._selected_paths:
      return cls._selected_paths
    if cls._background_path is not None:
      return [cls._background_path]
    return []

  @classmethod
  def _current_metadata_path(cls):
    open_paths = cls._current_open_paths()
    if len(open_paths) != 1:
      return None
    open_path = open_paths[0]
    if cls._metadata_container_path_from_path(open_path) is None:
      return None
    return open_path

  @classmethod
  def _activate_open_action(cls, action, parameter):
    paths = cls._current_open_paths()
    if not paths:
      cls._show_error("AMC open failed", "No current path is selected.")
      return
    print(f"AMC open action: {', '.join(paths)}")
    cls._run_amc_command(["amc", "--gui", "open", *paths], title="AMC open failed")

  @classmethod
  def _activate_open_metadata_editor_action(cls, action, parameter):
    path = cls._current_metadata_path()
    if path is None:
      cls._show_error("AMC open-metadata-editor failed", "No current container path is selected.")
      return
    print(f"AMC open-metadata-editor action: {path}")
    cls._run_amc_command(["amc", "--gui", "open-metadata-editor", path], title="AMC open-metadata-editor failed")

  @classmethod
  def _activate_trash_action(cls, action, parameter):
    paths = cls._current_open_paths()
    if not paths:
      cls._show_error("AMC trash failed", "No current path is selected.")
      return
    print(f"AMC trash action: {', '.join(paths)}")
    cls._run_amc_command(["amc", "--gui", "trash", *paths], title="AMC trash failed")

  @staticmethod
  def _show_error(title, message):
    print(f"{title}: {message}", file=sys.stderr, flush=True)
    if shutil.which("zenity") is None:
      return
    subprocess.run([
      "zenity",
      "--error",
      f"--title={title}",
      f"--text={message}",
    ], check=False)

  @staticmethod
  def _log_command_output(command, result):
    command_text = " ".join(command)
    print(f"AMC command exit={result.returncode}: {command_text}", flush=True)
    stdout = result.stdout.rstrip()
    stderr = result.stderr.rstrip()
    if stdout:
      print(f"AMC command stdout:\n{stdout}", flush=True)
    if stderr:
      print(f"AMC command stderr:\n{stderr}", file=sys.stderr, flush=True)

  @staticmethod
  def _log_command_file_output(command, returncode, stdout_text, stderr_text):
    command_text = " ".join(command)
    print(f"AMC command exit={returncode}: {command_text}", flush=True)
    stdout = stdout_text.rstrip()
    stderr = stderr_text.rstrip()
    if stdout:
      print(f"AMC command stdout:\n{stdout}", flush=True)
    if stderr:
      print(f"AMC command stderr:\n{stderr}", file=sys.stderr, flush=True)

  @classmethod
  def _run_amc_command_sync(cls, command, title):
    try:
      result = subprocess.run(command, capture_output=True, text=True)
    except Exception as ex:
      cls._show_error(title, str(ex))
      return False

    cls._log_command_output(command, result)

    if result.returncode != 0:
      details = result.stderr.strip() or result.stdout.strip() or f"command failed with exit code {result.returncode}"
      cls._show_error(title, details)
      return False
    return True

  @classmethod
  def _run_amc_command(cls, command, title):
    actual_command = _resolve_command(command)
    if actual_command is None:
      cls._show_error(title, f"command not found: {command[0]}")
      return False

    print(f"AMC launching command: {' '.join(actual_command)}", flush=True)

    stdout_file = None
    stderr_file = None
    stdout_path = None
    stderr_path = None

    try:
      env = dict(os.environ)
      env["PYTHONUNBUFFERED"] = "1"
      stdout_file = tempfile.NamedTemporaryFile(prefix="amc-nautilus-out-", delete=False)
      stderr_file = tempfile.NamedTemporaryFile(prefix="amc-nautilus-err-", delete=False)
      stdout_path = stdout_file.name
      stderr_path = stderr_file.name
      process = subprocess.Popen(
        actual_command,
        stdout=stdout_file,
        stderr=stderr_file,
        env=env,
        cwd=_repo_root(),
        start_new_session=True,
        close_fds=True,
      )
    except Exception:
      print(traceback.format_exc(), file=sys.stderr, flush=True)
      if stdout_file is not None:
        stdout_file.close()
      if stderr_file is not None:
        stderr_file.close()
      for path in [stdout_path, stderr_path]:
        if path and os.path.exists(path):
          try:
            os.remove(path)
          except OSError:
            pass
      cls._show_error(title, "command launch failed")
      return False

    stdout_file.close()
    stderr_file.close()
    print(f"AMC launched pid={process.pid}", flush=True)

    def worker():
      try:
        print(f"AMC worker wait pid={process.pid}", flush=True)
        returncode = process.wait(timeout=30)
        with open(stdout_path) as f:
          stdout_text = f.read()
        with open(stderr_path) as f:
          stderr_text = f.read()
        print(f"AMC worker pid={process.pid} finished", flush=True)
        cls._log_command_file_output(actual_command, returncode, stdout_text, stderr_text)
        if returncode != 0:
          print(f"AMC command failed, error should already be reported by amc: exit={returncode}", file=sys.stderr, flush=True)
      except subprocess.TimeoutExpired:
        print(f"AMC worker timeout pid={process.pid}: {' '.join(actual_command)}", file=sys.stderr, flush=True)
        try:
          process.kill()
        except Exception:
          pass
        cls._show_error(title, "command timed out")
      except Exception:
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        cls._show_error(title, "command monitoring failed")
      finally:
        for path in [stdout_path, stderr_path]:
          if path and os.path.exists(path):
            try:
              os.remove(path)
            except OSError:
              pass

    threading.Thread(target=worker, daemon=True).start()
    return True

  @staticmethod
  def _file_path_from_info(file_info):
    uri = file_info.get_uri()
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme != "file":
      return None
    return urllib.parse.unquote(parsed.path)

  @classmethod
  def _metadata_container_path_from_path(cls, path):
    return cls._enclosing_container_from_path(path)

  @classmethod
  def _enclosing_container_from_path(cls, path):
    current = os.path.normpath(os.path.abspath(path))
    if cls._is_container_dir_path(current):
      return current

    while True:
      parent = os.path.dirname(current)
      if parent == current:
        return None
      if cls._is_container_dir_path(parent):
        return parent
      current = parent

  @staticmethod
  def _is_container_dir_path(path):
    return os.path.isdir(path) and (path.endswith(".amc") or os.path.isfile(os.path.join(path, "#amc.st")))

  def _file_path(self, file_info):
    return self._file_path_from_info(file_info)

  def _local_path(self, file_info):
    path = self._file_path(file_info)
    return path

  def _is_container_dir(self, path):
    return self._is_container_dir_path(path)

  def _enclosing_container(self, path):
    return self._enclosing_container_from_path(path)

  def _metadata_container_path(self, path):
    container = self._enclosing_container(path)
    if container is None:
      return None
    return container

  def _is_local_regular_file(self, file_info):
    if file_info.is_directory():
      return False
    return self._file_path(file_info) is not None

  def _containerize_paths_from_selection(self, files):
    if not files:
      return None
    paths = []
    for file_info in files:
      if not self._is_local_regular_file(file_info):
        return None
      path = self._file_path(file_info)
      if path is None:
        return None
      paths.append(path)
    return paths

  def _folderize_paths_from_selection(self, files):
    if not files:
      return None
    paths = []
    for file_info in files:
      path = self._local_path(file_info)
      if path is None:
        return None
      paths.append(path)
    return paths

  def _local_paths_from_selection(self, files):
    if not files:
      return None
    paths = []
    for file_info in files:
      path = self._local_path(file_info)
      if path is None:
        return None
      paths.append(path)
    return paths

  def _run_amc_open(self, menu, paths):
    print(f"AMC open: {', '.join(paths)}")
    self._run_amc_command(["amc", "--gui", "open", *paths], title="AMC open failed")

  def _run_amc_goto(self, menu, paths):
    print(f"AMC goto: {', '.join(paths)}")
    self._run_amc_command(["amc", "--gui", "goto", *paths], title="AMC goto failed")

  def _run_amc_open_metadata_editor(self, menu, path):
    print(f"AMC open-metadata-editor: {path}")
    self._run_amc_command(["amc", "--gui", "open-metadata-editor", path], title="AMC open-metadata-editor failed")

  def _run_amc_containerize(self, menu, paths):
    print(f"AMC containerize: {', '.join(paths)}")
    self._run_amc_command(["amc", "--gui", "containerize", "--commit", *paths], title="AMC containerize failed")

  def _run_amc_folderize(self, menu, paths):
    print(f"AMC folderize: {', '.join(paths)}")
    self._run_amc_command(["amc", "--gui", "folderize", *paths], title="AMC folderize failed")

  def _run_amc_create_list(self, menu, paths):
    print(f"AMC list: {', '.join(paths)}")
    try:
      list_directory = self._current_list_directory()
    except ValueError as ex:
      self._show_error("AMC create-list failed", str(ex))
      return
    command = ["amc", "--gui", "create-list"]
    command.extend(["--directory", list_directory])
    command.extend(paths)
    self._run_amc_command(command, title="AMC create-list failed")

  def _run_amc_create_list_semi_rooted(self, menu, paths):
    print(f"AMC list (semi-rooted): {', '.join(paths)}")
    try:
      list_directory = self._current_list_directory()
    except ValueError as ex:
      self._show_error("AMC create-list (semi-rooted) failed", str(ex))
      return
    command = ["amc", "--gui", "create-list", "--semi-rooted"]
    command.extend(["--directory", list_directory])
    command.extend(paths)
    self._run_amc_command(command, title="AMC create-list (semi-rooted) failed")

  def _run_amc_create_list_combine(self, menu, paths):
    print(f"AMC combine lists: {', '.join(paths)}")
    try:
      list_directory = self._current_list_directory()
    except ValueError as ex:
      self._show_error("AMC combine lists failed", str(ex))
      return
    command = ["amc", "--gui", "create-list", "--combine"]
    command.extend(["--directory", list_directory])
    command.extend(paths)
    self._run_amc_command(command, title="AMC combine lists failed")

  def _run_amc_rename(self, menu, paths):
    print(f"AMC rename requested: {', '.join(paths)}")
    command = ["amc", "--gui", "rename", "--commit", *paths]
    self._run_amc_command(command, title="AMC rename failed")

  def _run_amc_trash(self, menu, paths):
    print(f"AMC trash: {', '.join(paths)}")
    self._run_amc_command(["amc", "--gui", "trash", *paths], title="AMC trash failed")

  @classmethod
  def _current_list_directory(cls):
    if cls._background_path is None:
      raise ValueError("No background Nautilus directory context is available.")
    directory = os.path.abspath(cls._background_path)
    if not os.path.isdir(directory):
      raise ValueError(f"Background Nautilus directory is invalid: {directory}")
    return directory

  def get_file_items(self, files):
    self._set_file_context(files)
    items = []

    rename_paths = self._local_paths_from_selection(files)
    if rename_paths is not None:
      rename_item = Nautilus.MenuItem(
        name="AmcMenuExtension::RenamePaths",
        label="AMC rename",
        tip="Rename selected items with optional regex replacement",
      )
      rename_item.connect("activate", self._run_amc_rename, rename_paths)
      items.append(rename_item)

      trash_item = Nautilus.MenuItem(
        name="AmcMenuExtension::TrashPaths",
        label="AMC trash",
        tip="Move selected items to trash using AMC",
      )
      trash_item.connect("activate", self._run_amc_trash, rename_paths)
      items.append(trash_item)

    open_paths = self._local_paths_from_selection(files)
    if open_paths is not None:
      open_item = Nautilus.MenuItem(
        name="AmcMenuExtension::OpenPath",
        label="AMC open",
        tip="Open selected path",
      )
      open_item.connect("activate", self._run_amc_open, open_paths)
      items.append(open_item)

      goto_item = Nautilus.MenuItem(
        name="AmcMenuExtension::GotoPath",
        label="AMC goto",
        tip="Open containing location for selected path",
      )
      goto_item.connect("activate", self._run_amc_goto, open_paths)
      items.append(goto_item)

    if len(files) == 1:
      open_path = self._local_path(files[0])
      if open_path is not None:
        metadata_container_path = self._metadata_container_path(open_path)
        if metadata_container_path is not None:
          metadata_item = Nautilus.MenuItem(
            name="AmcMenuExtension::OpenMetadataEditorPath",
            label="AMC open-metadata-editor",
            tip="Open container in configured metadata editor",
          )
          metadata_item.connect("activate", self._run_amc_open_metadata_editor, open_path)
          items.append(metadata_item)

    containerize_paths = self._containerize_paths_from_selection(files)
    if containerize_paths is not None:
      containerize_item = Nautilus.MenuItem(
        name="AmcMenuExtension::ContainerizeFiles",
        label="AMC containerize",
        tip="Create a .amc container from selected files",
      )
      containerize_item.connect("activate", self._run_amc_containerize, containerize_paths)
      items.append(containerize_item)

    folderize_paths = self._folderize_paths_from_selection(files)
    if folderize_paths is not None:
      folderize_item = Nautilus.MenuItem(
        name="AmcMenuExtension::FolderizeFiles",
        label="AMC folderize",
        tip="Move selected files or directories into a new folder",
      )
      folderize_item.connect("activate", self._run_amc_folderize, folderize_paths)
      items.append(folderize_item)

      create_list_item = Nautilus.MenuItem(
        name="AmcMenuExtension::CreateListFiles",
        label="AMC list",
        tip="Create an .amcl.st list from selected paths",
      )
      create_list_item.connect("activate", self._run_amc_create_list, folderize_paths)
      items.append(create_list_item)

      create_list_semi_rooted_item = Nautilus.MenuItem(
        name="AmcMenuExtension::CreateListSemiRootedFiles",
        label="AMC list (semi-rooted)",
        tip="Create an .amcl.st list with .../ semi-rooted paths",
      )
      create_list_semi_rooted_item.connect("activate", self._run_amc_create_list_semi_rooted, folderize_paths)
      items.append(create_list_semi_rooted_item)

      combine_lists_item = Nautilus.MenuItem(
        name="AmcMenuExtension::CreateCombinedListFiles",
        label="AMC combine lists",
        tip="Create a combined .amcl.st list from paths and list entries",
      )
      combine_lists_item.connect("activate", self._run_amc_create_list_combine, folderize_paths)
      items.append(combine_lists_item)

    return items

  def get_background_items(self, current_folder):
    self._set_background_context(current_folder)
    folder_path = self._local_path(current_folder)
    if folder_path is None:
      return []

    item = Nautilus.MenuItem(
      name="AmcMenuExtension::OpenBackgroundPath",
      label="AMC open",
      tip="Open current folder",
    )
    item.connect("activate", self._run_amc_open, [folder_path])

    goto_item = Nautilus.MenuItem(
      name="AmcMenuExtension::GotoBackgroundPath",
      label="AMC goto",
      tip="Open containing location for current folder",
    )
    goto_item.connect("activate", self._run_amc_goto, [folder_path])

    items = [item, goto_item]
    metadata_container_path = self._metadata_container_path(folder_path)
    if metadata_container_path is not None:
      metadata_item = Nautilus.MenuItem(
        name="AmcMenuExtension::OpenMetadataEditorBackground",
        label="AMC open-metadata-editor",
        tip="Open container in configured metadata editor",
      )
      metadata_item.connect("activate", self._run_amc_open_metadata_editor, folder_path)
      items.append(metadata_item)

    return items
