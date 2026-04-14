from types import SimpleNamespace

import pytest

from amc.local import folderize


def test_folderize_moves_files_into_new_folder(tmp_path):
  file_a = tmp_path / "a.txt"
  file_b = tmp_path / "b.txt"
  file_a.write_text("a")
  file_b.write_text("b")

  args = SimpleNamespace(directory=None, folder_name="group", include_extension=False, files=[str(file_a), str(file_b)])
  folderize.folderize(args)

  assert (tmp_path / "group").is_dir()
  assert (tmp_path / "group" / "a.txt").is_file()
  assert (tmp_path / "group" / "b.txt").is_file()


def test_folderize_rejects_duplicate_basenames(tmp_path):
  d1 = tmp_path / "d1"
  d2 = tmp_path / "d2"
  d1.mkdir()
  d2.mkdir()
  (d1 / "same.txt").write_text("1")
  (d2 / "same.txt").write_text("2")

  args = SimpleNamespace(directory=str(tmp_path), folder_name="x", include_extension=False, files=[str(d1 / "same.txt"), str(d2 / "same.txt")])
  with pytest.raises(ValueError, match="distinct basenames"):
    folderize.folderize(args)


def test_folderize_requires_shared_parent_without_directory(tmp_path):
  a_dir = tmp_path / "a"
  b_dir = tmp_path / "b"
  a_dir.mkdir()
  b_dir.mkdir()
  a = a_dir / "a.txt"
  b = b_dir / "b.txt"
  a.write_text("a")
  b.write_text("b")

  args = SimpleNamespace(directory=None, folder_name=None, include_extension=False, files=[str(a), str(b)])
  with pytest.raises(ValueError, match="share a common parent"):
    folderize.folderize(args)
