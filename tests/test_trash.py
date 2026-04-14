from types import SimpleNamespace

import pytest

from amc.local import trash


def test_trash_command_prefers_trash_put(monkeypatch):
  monkeypatch.setattr(trash.shutil, "which", lambda name: "/usr/bin/trash-put" if name == "trash-put" else None)
  assert trash._trash_command() == "trash-put"


def test_trash_command_falls_back_to_trash(monkeypatch):
  monkeypatch.setattr(trash.shutil, "which", lambda name: "/usr/bin/trash" if name == "trash" else None)
  assert trash._trash_command() == "trash"


def test_trash_command_errors_when_not_installed(monkeypatch):
  monkeypatch.setattr(trash.shutil, "which", lambda _name: None)
  with pytest.raises(RuntimeError, match="trash-cli"):
    trash._trash_command()


def test_trash_runs_command_and_raises_on_failure(monkeypatch, tmp_path):
  p = tmp_path / "file.txt"
  p.write_text("x")
  monkeypatch.setattr(trash, "_trash_command", lambda: "trash-put")

  class Result:
    returncode = 1

  monkeypatch.setattr(trash.subprocess, "run", lambda _cmd, check=False: Result())

  with pytest.raises(RuntimeError, match="failed"):
    trash.trash(SimpleNamespace(paths=[str(p)]))
