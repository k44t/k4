import os
from types import SimpleNamespace

import pytest

from amc.local import meta


def test_meta_non_recursive_supports_multiple_paths(tmp_path):
  c1 = tmp_path / "a.amc"
  c2 = tmp_path / "b.amc"
  c1.mkdir()
  c2.mkdir()
  (c1 / "#amc.st").write_text("main:: one.txt\n")
  (c2 / "#amc.st").write_text("main:: two.txt\n")

  args = SimpleNamespace(
    recursive=False,
    match_name=False,
    directories_only=False,
    files_only=False,
    directory=None,
    sets=[("test", "name", "2"), ("test", "name", "4")],
    values=[str(c1), str(c2)],
  )
  meta.meta(args)

  assert (c1 / "#test.st").read_text().strip() == "name:: 4"
  assert (c2 / "#test.st").read_text().strip() == "name:: 4"


def test_meta_recursive_requires_single_pattern():
  args = SimpleNamespace(
    recursive=True,
    match_name=False,
    directories_only=False,
    files_only=False,
    directory=None,
    sets=[("test", "name", "2")],
    values=[r"^./a$", r"^./b$"],
  )
  with pytest.raises(ValueError, match="exactly one regex pattern"):
    meta.meta(args)


def test_meta_recursive_applies_pattern_to_discovery(tmp_path):
  container = tmp_path / "target.amc"
  container.mkdir()
  nested = container / "inside.txt"
  nested.write_text("x")
  (container / "#amc.st").write_text("main:: inside.txt\n")

  args = SimpleNamespace(
    recursive=True,
    match_name=False,
    directories_only=False,
    files_only=False,
    directory=str(tmp_path),
    sets=[("test", "name", "2")],
    values=[rf"^{container}$"],
  )
  meta.meta(args)

  assert (container / "#test.st").read_text().strip() == "name:: 2"


def test_meta_non_recursive_rejects_directory_without_recursive(tmp_path):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: f.txt\n")

  args = SimpleNamespace(
    recursive=False,
    match_name=False,
    directories_only=False,
    files_only=False,
    directory=str(tmp_path),
    sets=[("test", "name", "2")],
    values=[str(container)],
  )
  with pytest.raises(ValueError, match="--directory can only"):
    meta.meta(args)


def test_meta_recursive_match_name_matches_basename(tmp_path):
  container = tmp_path / "target.amc"
  container.mkdir()
  nested = container / "inside.txt"
  nested.write_text("x")
  (container / "#amc.st").write_text("main:: inside.txt\n")

  args = SimpleNamespace(
    recursive=True,
    match_name=True,
    directories_only=False,
    files_only=False,
    directory=str(tmp_path),
    sets=[("test", "name", "2")],
    values=[r"^inside\.txt$"],
  )
  meta.meta(args)

  assert (container / "#test.st").read_text().strip() == "name:: 2"


def test_meta_normalizes_key_with_trailing_colons(tmp_path):
  container = tmp_path / "target.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: inside.txt\n")

  args = SimpleNamespace(
    recursive=False,
    match_name=False,
    directories_only=False,
    files_only=False,
    directory=None,
    sets=[("test", "count::", "1")],
    values=[str(container)],
  )
  meta.meta(args)

  assert (container / "#test.st").read_text().strip() == "count:: 1"
