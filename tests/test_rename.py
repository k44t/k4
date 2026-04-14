import os
from types import SimpleNamespace

import pytest

from amc.local import rename


def make_args(**overrides):
  base = dict(
    gui=False,
    command_gui=False,
    recursive=False,
    match_name=False,
    exclude_extension=False,
    directories_only=False,
    files_only=False,
    full_path=False,
    directory=None,
    commit=False,
    synchronize_main=False,
    rename_to_original=False,
    treat_containers_as_normal_directories=False,
    container_content=False,
    container_meta=False,
    container_content_only=False,
    container_only=False,
    overwrite=False,
    sanitize_name=False,
    sanitize_path=False,
    values=[],
  )
  base.update(overrides)
  return SimpleNamespace(**base)


def test_non_recursive_requires_gui_before_processing(tmp_path):
  p = tmp_path / "x.txt"
  p.write_text("x")
  args = make_args(values=[str(p)])
  with pytest.raises(ValueError, match="requires --gui"):
    rename.rename(args)


def test_sanitize_path_requires_full_path(tmp_path):
  p = tmp_path / "x.txt"
  p.write_text("x")
  args = make_args(recursive=True, sanitize_path=True, values=[r"^.*$", "x"])
  with pytest.raises(ValueError, match="--full-path"):
    rename.rename(args)


def test_recursive_default_rejects_path_target_without_full_path(tmp_path):
  f = tmp_path / "a.txt"
  f.write_text("x")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=False,
    values=[r"^.*a\.txt$", "nested/b.txt"],
  )
  with pytest.raises(ValueError, match="unless --full-path"):
    rename.rename(args)


def test_recursive_full_path_creates_parent_dirs_on_commit(tmp_path):
  f = tmp_path / "a.txt"
  f.write_text("x")

  args = make_args(
    recursive=True,
    full_path=True,
    directory=str(tmp_path),
    commit=True,
    values=[rf"^{tmp_path}/a\.txt$", str(tmp_path / "sub" / "new.txt")],
  )
  rename.rename(args)

  assert not f.exists()
  assert (tmp_path / "sub" / "new.txt").is_file()


def test_recursive_match_name_matches_basename_only(tmp_path):
  nested = tmp_path / "nested"
  nested.mkdir()
  f = nested / "a.txt"
  f.write_text("x")

  args = make_args(
    recursive=True,
    match_name=True,
    directory=str(tmp_path),
    commit=True,
    values=[r"^a\.txt$", "b.txt"],
  )
  rename.rename(args)

  assert not f.exists()
  assert (nested / "b.txt").is_file()


def test_recursive_container_directory_matches_without_trailing_separator(tmp_path):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: a.txt\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    container_only=True,
    values=[rf"^{container}$", "y.amc"],
  )
  rename.rename(args)
  assert not container.exists()
  assert (tmp_path / "y.amc").is_dir()


def test_recursive_match_name_renames_container_with_basename_capture(tmp_path):
  container = tmp_path / "old.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: a.txt\n")

  args = make_args(
    recursive=True,
    match_name=True,
    directory=str(tmp_path),
    commit=True,
    container_only=True,
    values=[r"^(old)(\.amc)$", r"\1-renamed\2"],
  )
  rename.rename(args)

  assert not container.exists()
  assert (tmp_path / "old-renamed.amc").is_dir()


def test_recursive_match_name_exclude_extension_handles_container_name(tmp_path):
  container = tmp_path / "Movie [1080p].mkv.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: clip.mkv\n")

  args = make_args(
    recursive=True,
    match_name=True,
    exclude_extension=True,
    directory=str(tmp_path),
    commit=True,
    container_only=True,
    values=[r"(.+?)\s*\[[0-9]+p\](.+)", r"\1\2"],
  )
  rename.rename(args)

  assert not container.exists()
  assert (tmp_path / "Movie.mkv.amc").is_dir()


def dir_pattern(path):
  return rf"^{path}$"


def test_container_content_updates_main_entry(tmp_path):
  container = tmp_path / "x.amc"
  container.mkdir()
  main_file = container / "movie.mkv"
  main_file.write_text("x")
  state = container / "#amc.st"
  state.write_text("main:: movie.mkv\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    container_content=True,
    values=[rf"^{container}/movie\.mkv$", "renamed.mkv"],
  )
  rename.rename(args)

  assert not main_file.exists()
  assert (container / "renamed.mkv").is_file()
  assert "main:: renamed.mkv" in state.read_text()


def test_non_recursive_renames_file_within_container_without_container_flags(tmp_path, monkeypatch):
  container = tmp_path / "x.amc"
  container.mkdir()
  main_file = container / "movie.mkv"
  main_file.write_text("x")
  state = container / "#amc.st"
  state.write_text("main:: movie.mkv\n")

  monkeypatch.setattr(rename, "_prompt_rename_dialog", lambda _: ("renamed.mkv", "", False))

  args = make_args(
    command_gui=True,
    commit=True,
    values=[str(main_file)],
  )
  rename.rename(args)

  assert not main_file.exists()
  assert (container / "renamed.mkv").is_file()
  assert "main:: renamed.mkv" in state.read_text()


def test_container_content_excludes_amc_state_file(tmp_path):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: #amc.st\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=False,
    container_content=True,
    container_meta=True,
    values=[rf"^{container}/#amc\.st$", "x.st"],
  )
  rename.rename(args)
  assert (container / "#amc.st").is_file()


def test_treat_containers_as_normal_directories_allows_amc_state_file(tmp_path):
  container = tmp_path / "x.amc"
  container.mkdir()
  state = container / "#amc.st"
  state.write_text("main:: movie.mkv\n")

  args = make_args(
    recursive=True,
    full_path=True,
    treat_containers_as_normal_directories=True,
    directory=str(tmp_path),
    commit=True,
    values=[rf"^{container}/#amc\.st$", "#renamed.st"],
  )
  rename.rename(args)

  assert not state.exists()
  assert (container / "#renamed.st").is_file()


def test_synchronize_main_renames_main_even_when_name_differs(tmp_path):
  source = tmp_path / "old.amc"
  source.mkdir()
  main = source / "different.mp4"
  main.write_text("x")
  (source / "#amc.st").write_text("main:: different.mp4\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    synchronize_main=True,
    values=[dir_pattern(source), "new.amc"],
  )
  rename.rename(args)

  target = tmp_path / "new.amc"
  assert target.is_dir()
  assert not (target / "different.mp4").exists()
  assert (target / "new").is_file()
  assert "main:: new" in (target / "#amc.st").read_text()


def test_synchronize_main_dry_run_logs_main_rename(tmp_path, capsys):
  source = tmp_path / "old.amc"
  source.mkdir()
  (source / "different.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: different.mp4\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=False,
    synchronize_main=True,
    values=[dir_pattern(source), "new.amc"],
  )
  rename.rename(args)

  out = capsys.readouterr().out
  assert f"NOT renaming: {source} --> {tmp_path / 'new.amc'}" in out
  assert "NOT renaming [main]: different.mp4 --> new" in out
  assert source.is_dir()
  assert (source / "different.mp4").is_file()


def test_synchronize_main_respects_overwrite(tmp_path):
  source = tmp_path / "old.amc"
  source.mkdir()
  (source / "movie.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: movie.mp4\n")

  target = tmp_path / "new.amc"
  target.mkdir()
  (target / "new").write_text("exists")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    synchronize_main=True,
    overwrite=False,
    values=[dir_pattern(source), "new.amc"],
  )
  with pytest.raises(ValueError, match="target path already exists"):
    rename.rename(args)


def test_synchronize_main_allows_recursive_source_only_sync_mode(tmp_path):
  source = tmp_path / "old.amc"
  source.mkdir()
  (source / "different.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: different.mp4\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    synchronize_main=True,
    values=[dir_pattern(source)],
  )
  rename.rename(args)

  assert source.is_dir()
  assert not (source / "different.mp4").exists()
  assert (source / "old").is_file()
  assert "main:: old" in (source / "#amc.st").read_text()


def test_synchronize_main_empty_target_is_sync_only(tmp_path):
  source = tmp_path / "old.amc"
  source.mkdir()
  (source / "different.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: different.mp4\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    synchronize_main=True,
    values=[dir_pattern(source), ""],
  )
  rename.rename(args)

  assert source.is_dir()
  assert not (source / "different.mp4").exists()
  assert (source / "old").is_file()
  assert "main:: old" in (source / "#amc.st").read_text()


def test_synchronize_main_does_not_duplicate_extension_from_container_name(tmp_path):
  source = tmp_path / "x.mp4.amc"
  source.mkdir()
  (source / "clip.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: clip.mp4\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    synchronize_main=True,
    values=[dir_pattern(source)],
  )
  rename.rename(args)

  assert not (source / "clip.mp4").exists()
  assert (source / "x.mp4").is_file()
  assert "main:: x.mp4" in (source / "#amc.st").read_text()


def test_rename_to_original_requires_source_only(tmp_path):
  args = make_args(
    recursive=True,
    rename_to_original=True,
    values=[r"^.*$", "ignored"],
  )
  with pytest.raises(ValueError, match="requires SOURCE only"):
    rename.rename(args)


def test_rename_to_original_renames_container_from_state(tmp_path):
  source = tmp_path / "temp.amc"
  source.mkdir()
  (source / "movie.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: movie.mp4\noriginal-name:: My Original Name\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    rename_to_original=True,
    values=[dir_pattern(source)],
  )
  rename.rename(args)

  target = tmp_path / "My Original Name.amc"
  assert target.is_dir()
  assert (target / "movie.mp4").is_file()


def test_rename_to_original_with_synchronize_main_syncs_main(tmp_path):
  source = tmp_path / "temp.amc"
  source.mkdir()
  (source / "clip.mp4").write_text("x")
  (source / "#amc.st").write_text("main:: clip.mp4\noriginal-name:: Target.mov\n")

  args = make_args(
    recursive=True,
    directory=str(tmp_path),
    commit=True,
    rename_to_original=True,
    synchronize_main=True,
    values=[dir_pattern(source)],
  )
  rename.rename(args)

  target = tmp_path / "Target.mov.amc"
  assert target.is_dir()
  assert not (target / "clip.mp4").exists()
  assert (target / "Target.mov").is_file()
  assert "main:: Target.mov" in (target / "#amc.st").read_text()
