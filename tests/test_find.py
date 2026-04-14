import re
from types import SimpleNamespace

import pytest

from amc.local import find


def test_find_requires_recursive():
  args = SimpleNamespace(
    recursive=False,
    directory=None,
    match_name=False,
    directories_only=False,
    files_only=False,
    treat_containers_as_normal_directories=False,
    container_content=False,
    container_meta=False,
    container_content_only=False,
    container_only=False,
    patterns=[r"^.*$"],
  )
  with pytest.raises(ValueError, match="requires --recursive"):
    find.find(args)


def test_find_container_directory_matches_without_trailing_separator(tmp_path, capsys):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: a.txt\n")

  args = SimpleNamespace(
    recursive=True,
    directory=str(tmp_path),
    match_name=False,
    directories_only=False,
    files_only=False,
    treat_containers_as_normal_directories=False,
    container_content=False,
    container_meta=False,
    container_content_only=False,
    container_only=True,
    patterns=[rf"^{re.escape(str(container))}$"],
  )
  find.find(args)
  assert capsys.readouterr().out.strip() == str(container)


def test_find_match_name_matches_container_basename_without_trailing_separator(tmp_path, capsys):
  container = tmp_path / "x.amc"
  container.mkdir()
  (container / "#amc.st").write_text("main:: a.txt\n")

  args = SimpleNamespace(
    recursive=True,
    directory=str(tmp_path),
    match_name=True,
    directories_only=False,
    files_only=False,
    treat_containers_as_normal_directories=False,
    container_content=False,
    container_meta=False,
    container_content_only=False,
    container_only=True,
    patterns=[r"^x\.amc$"],
  )
  find.find(args)
  assert capsys.readouterr().out.strip() == str(container)
