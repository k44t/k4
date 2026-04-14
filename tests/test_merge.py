from types import SimpleNamespace

import pytest

from amc.local import merge


def _args(source, target, commit=False, overwrite=False):
  return SimpleNamespace(source=str(source), target=str(target), commit=commit, overwrite=overwrite)


def test_copy_dry_run_logs_st_style_tree_lines_and_does_not_modify(tmp_path, capsys):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "new.txt").write_text("new")
  (source / "a:b.txt").write_text("colon")
  (source / "sub").mkdir()
  (source / "sub" / "existing.txt").write_text("source")
  (target / "sub").mkdir()
  (target / "sub" / "existing.txt").write_text("target")

  merge.copy_tree(_args(source, target, commit=False, overwrite=False))

  out = capsys.readouterr().out.strip().splitlines()
  assert out == [
    "NOT merging:: sub",
    "  ERROR - ALREADY EXISTS:: existing.txt",
    "NOT adding:: a:b.txt",
    "NOT adding:: new.txt",
    "ERRORS were encountered when computing the merge.",
  ]
  assert (target / "new.txt").exists() is False
  assert (target / "sub" / "existing.txt").read_text() == "target"


def test_copy_commit_with_overwrite_replaces_target_file(tmp_path):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "a.txt").write_text("new")
  (target / "a.txt").write_text("old")

  merge.copy_tree(_args(source, target, commit=True, overwrite=True))

  assert (target / "a.txt").read_text() == "new"
  assert (source / "a.txt").read_text() == "new"


def test_move_commit_moves_files_and_removes_empty_source_dirs(tmp_path):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "sub").mkdir()
  (source / "sub" / "new.txt").write_text("x")

  merge.move_tree(_args(source, target, commit=True, overwrite=False))

  assert (target / "sub" / "new.txt").read_text() == "x"
  assert source.exists() is False


def test_move_precomputes_and_fails_before_moving_anything(tmp_path):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "safe.txt").write_text("safe")
  (source / "clash").mkdir()
  (source / "clash" / "inside.txt").write_text("x")
  (target / "clash").write_text("not a directory")

  result = merge.move_tree(_args(source, target, commit=True, overwrite=False))
  assert result == 1

  assert (source / "safe.txt").exists()
  assert (target / "safe.txt").exists() is False


def test_copy_reports_footer_when_errors_are_present(tmp_path, capsys):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "a.txt").write_text("new")
  (target / "a.txt").write_text("old")

  result = merge.copy_tree(_args(source, target, commit=False, overwrite=False))

  assert result == 1
  out = capsys.readouterr().out.strip().splitlines()
  assert out == [
    "ERROR - ALREADY EXISTS:: a.txt",
    "ERRORS were encountered when computing the merge.",
  ]


def test_copy_dry_run_overwrite_logs_not_overwriting(tmp_path, capsys):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "a.txt").write_text("new")
  (target / "a.txt").write_text("old")

  merge.copy_tree(_args(source, target, commit=False, overwrite=True))

  out = capsys.readouterr().out.strip()
  assert out == "NOT overwriting:: a.txt"


def test_copy_commit_overwrite_logs_st_style_tree_lines(tmp_path, capsys):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "a.txt").write_text("new")
  (source / "sub").mkdir()
  (source / "sub" / "b.txt").write_text("b")
  (target / "a.txt").write_text("old")

  merge.copy_tree(_args(source, target, commit=True, overwrite=True))

  out = capsys.readouterr().out.strip().splitlines()
  assert out == [
    "adding:: sub",
    "  adding:: b.txt",
    "OVERWRITING:: a.txt",
  ]


def test_copy_dry_run_logs_nested_components_line_by_line(tmp_path, capsys):
  source = tmp_path / "source"
  target = tmp_path / "target"
  source.mkdir()
  target.mkdir()

  (source / "tango-americano").mkdir()
  (source / "tango-americano" / "ballroom-feed").mkdir()
  (source / "tango-americano" / "ballroom-feed" / "American Smooth.mp4.amc").write_text("x")
  (target / "tango-americano").mkdir()

  merge.copy_tree(_args(source, target, commit=False, overwrite=False))

  out = capsys.readouterr().out.strip().splitlines()
  assert out == [
    "NOT merging:: tango-americano",
    "  NOT adding:: ballroom-feed",
    "    NOT adding:: American Smooth.mp4.amc",
  ]
