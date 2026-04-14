import json
from types import SimpleNamespace

import pytest

from amc.local import containers


def test_create_list_writes_relative_entries(tmp_path, monkeypatch):
  src = tmp_path / "photo.jpg"
  src.write_text("x")

  output = tmp_path / "list.amcl.st"
  args = SimpleNamespace(paths=[str(src)], directory=None, list_path=str(output), absolute=False, semi_rooted=False, combine=False)
  containers.create_list(args)

  text = output.read_text().strip()
  assert text == "-:: ./photo.jpg"


def test_create_list_uses_uuid_for_container(tmp_path):
  container = tmp_path / "item.amc"
  container.mkdir()
  (container / "#amc.st").write_text("uuidv7:: 1234\n")

  output = tmp_path / "list.amcl.st"
  args = SimpleNamespace(paths=[str(container)], directory=None, list_path=str(output), absolute=False, semi_rooted=False, combine=False)
  containers.create_list(args)

  assert output.read_text().strip() == "1234:: ./item.amc"


def test_create_list_semi_rooted_writes_dotdotdot_paths(tmp_path):
  root = tmp_path / "project"
  root.mkdir()
  (root / "#semi-root.amc.st").write_text("")
  src = root / "nested" / "photo.jpg"
  src.parent.mkdir(parents=True)
  src.write_text("x")

  output = tmp_path / "list.amcl.st"
  args = SimpleNamespace(paths=[str(src)], directory=None, list_path=str(output), absolute=False, semi_rooted=True, combine=False)
  containers.create_list(args)

  assert output.read_text().strip() == "-:: .../nested/photo.jpg"


def test_create_list_semi_rooted_requires_existing_semi_root(tmp_path):
  src = tmp_path / "photo.jpg"
  src.write_text("x")
  output = tmp_path / "list.amcl.st"

  args = SimpleNamespace(paths=[str(src)], directory=None, list_path=str(output), absolute=False, semi_rooted=True, combine=False)
  with pytest.raises(ValueError, match="semi-root"):
    containers.create_list(args)


def test_create_list_rejects_absolute_and_semi_rooted_together(tmp_path):
  src = tmp_path / "photo.jpg"
  src.write_text("x")
  output = tmp_path / "list.amcl.st"

  args = SimpleNamespace(paths=[str(src)], directory=None, list_path=str(output), absolute=True, semi_rooted=True, combine=False)
  with pytest.raises(ValueError, match="cannot be used together"):
    containers.create_list(args)


def test_create_list_rejects_directory_with_list_path():
  with pytest.raises(ValueError, match="must not be used together"):
    containers._create_list_output_path(["/tmp/a"], directory="/tmp", list_path="/tmp/x.amcl.st")


def test_create_list_default_output_uses_cwd(tmp_path, monkeypatch):
  container = tmp_path / "item.amc"
  container.mkdir()
  (container / "#amc.st").write_text("uuidv7:: 1234\n")

  other_cwd = tmp_path / "other"
  other_cwd.mkdir()
  monkeypatch.chdir(other_cwd)

  output = containers._create_list_output_path([str(container)])
  assert output == str(other_cwd / "item.amcl.st")


def test_create_list_default_output_drops_container_suffix(tmp_path):
  container = tmp_path / "movie.mkv.amc"
  container.mkdir()
  (container / "#amc.st").write_text("uuidv7:: 1234\n")

  output = containers._create_list_output_path([str(container)], directory=str(tmp_path))
  assert output == str(tmp_path / "movie.mkv.amcl.st")


def test_create_list_default_output_avoids_double_amcl_suffix(tmp_path):
  source_list = tmp_path / "existing.amcl.st"
  source_list.write_text("-:: ./x\n")

  output = containers._create_list_output_path([str(source_list)], directory=str(tmp_path))
  assert output == str(tmp_path / "existing.amcl.st")


def test_create_list_combine_expands_list_entries_and_paths(tmp_path):
  file_a = tmp_path / "a.txt"
  file_a.write_text("a")
  dir_b = tmp_path / "b"
  dir_b.mkdir()
  file_c = tmp_path / "c.txt"
  file_c.write_text("c")

  nested_list = tmp_path / "nested.amcl.st"
  nested_list.write_text("-:: ./c.txt\n")

  source_list = tmp_path / "source.amcl.st"
  source_list.write_text("-:: ./a.txt\n-:: ./b\n-:: ./nested.amcl.st\n")

  output = tmp_path / "combined.amcl.st"
  args = SimpleNamespace(
    paths=[str(source_list), str(file_c)],
    directory=None,
    list_path=str(output),
    absolute=False,
    semi_rooted=False,
    combine=True,
  )
  containers.create_list(args)

  assert output.read_text().splitlines() == [
    "-:: ./a.txt",
    "-:: ./b",
    "-:: ./c.txt",
    "-:: ./c.txt",
  ]


def test_read_aml_targets_resolves_relative_and_absolute(tmp_path):
  nested = tmp_path / "a.txt"
  nested.write_text("x")
  absolute = tmp_path / "b.txt"
  absolute.write_text("y")
  list_path = tmp_path / "x.amcl.st"
  list_path.write_text(f"-:: ./a.txt\n-:: {absolute}\n")

  targets = containers._read_aml_targets(str(list_path))
  assert targets == [str(nested), str(absolute)]


def test_read_aml_targets_resolves_semi_root_paths(tmp_path):
  root = tmp_path / "project"
  root.mkdir()
  (root / "#semi-root.amc.st").write_text("")
  target = root / "hello.txt"
  target.write_text("x")

  nested = root / "sub"
  nested.mkdir()
  list_path = nested / "x.amcl.st"
  list_path.write_text("-:: .../hello.txt\n")

  targets = containers._read_aml_targets(str(list_path))
  assert targets == [str(target)]


def test_open_metadata_editor_uses_configured_binary(tmp_path, monkeypatch):
  container = tmp_path / "movie.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: clip.mp4\n")

  config_dir = tmp_path / ".config" / "amc"
  config_dir.mkdir(parents=True)
  config_path = config_dir / "config.json"
  config_path.write_text(json.dumps({"metadata-editor": "myeditor"}))

  monkeypatch.setattr(containers.os.path, "expanduser", lambda _p: str(config_path))

  calls = []
  monkeypatch.setattr(containers.subprocess, "run", lambda cmd, check=True: calls.append((cmd, check)))

  containers.open_metadata_editor(SimpleNamespace(path=str(container)))

  assert calls == [(["myeditor", str(container)], True)]


def test_metadata_editor_binary_rejects_whitespace(tmp_path, monkeypatch):
  config_dir = tmp_path / ".config" / "amc"
  config_dir.mkdir(parents=True)
  config_path = config_dir / "config.json"
  config_path.write_text(json.dumps({"metadata-editor": "bad editor"}))
  monkeypatch.setattr(containers.os.path, "expanduser", lambda _p: str(config_path))

  with pytest.raises(ValueError, match="only the editor binary"):
    containers._metadata_editor_binary()


def test_open_paths_opens_resolved_targets(monkeypatch):
  opened = []
  monkeypatch.setattr(containers, "_resolve_open_targets", lambda _source: ["/tmp/a", "/tmp/b"])
  monkeypatch.setattr(containers, "_open_path", lambda target: opened.append(target))

  containers.open_string_paths(["/tmp/list.amcl.st"])
  assert opened == ["/tmp/a", "/tmp/b"]


def test_goto_paths_open_container_directory_directory_and_file_parent(tmp_path, monkeypatch):
  container = tmp_path / "item.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: clip.mp4\n")

  directory = tmp_path / "folder"
  directory.mkdir()

  file_parent = tmp_path / "docs"
  file_parent.mkdir()
  file_path = file_parent / "note.txt"
  file_path.write_text("x")

  opened = []
  monkeypatch.setattr(containers, "_open_path", lambda target: opened.append(target))

  containers.goto_string_paths([str(container), str(directory), str(file_path)])
  assert opened == [str(container), str(directory), str(file_parent)]


def test_goto_paths_resolves_list_entries_to_locations(tmp_path, monkeypatch):
  container = tmp_path / "item.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: clip.mp4\n")

  source_dir = tmp_path / "media"
  source_dir.mkdir()
  source_file = source_dir / "video.mkv"
  source_file.write_text("x")

  list_path = tmp_path / "x.amcl.st"
  list_path.write_text("-:: ./item.amc\n-:: ./media/video.mkv\n")

  opened = []
  monkeypatch.setattr(containers, "_open_path", lambda target: opened.append(target))

  containers.goto_string_paths([str(list_path)])
  assert opened == [str(container), str(source_dir)]


def test_containerize_single_container_dry_run_does_not_spawn_open(tmp_path, monkeypatch):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: file.txt\n")
  (container / "file.txt").write_text("x")

  calls = []
  monkeypatch.setattr(containers.subprocess, "run", lambda cmd, check=True: calls.append((cmd, check)))

  args = SimpleNamespace(
    base=False,
    directory=None,
    dry_run=False,
    overwrite=False,
    sanitize_name=False,
    sanitize_path=False,
    recursive=False,
    commit=False,
    rename=None,
    set_meta=None,
    files=[str(container)],
  )
  containers.containerize(args)
  assert calls == []


def test_containerize_requires_files_in_plain_mode():
  args = SimpleNamespace(
    base=False,
    directory=None,
    dry_run=False,
    overwrite=False,
    sanitize_name=False,
    sanitize_path=False,
    recursive=False,
    commit=False,
    rename=None,
    set_meta=None,
    files=[],
  )
  with pytest.raises(ValueError, match="requires at least one file"):
    containers.containerize(args)


def test_containerize_recursive_match_name_uses_basename(tmp_path):
  source = tmp_path / "nested"
  source.mkdir()
  file_path = source / "clip.mp4"
  file_path.write_text("x")

  args = SimpleNamespace(
    base=False,
    directory=str(tmp_path),
    dry_run=False,
    overwrite=False,
    sanitize_name=False,
    sanitize_path=False,
    recursive=True,
    match_name=True,
    commit=True,
    rename=None,
    set_meta=None,
    files=[r"^clip\.mp4$"],
  )
  containers.containerize(args)

  target_container = tmp_path / "clip.mp4.amc"
  assert target_container.is_dir()
  assert (target_container / "clip.mp4").is_file()
