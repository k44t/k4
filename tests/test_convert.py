import re
from types import SimpleNamespace

import pytest

from amc.local import convert


def test_batch_process_raises_for_existing_target_without_overwrite(monkeypatch):
  def fake_tree(_root, handle_leaf, handle_exception=None):
    try:
      handle_leaf("./a.jpg")
    except Exception as ex:
      if handle_exception is not None:
        handle_exception(ex)
      raise

  monkeypatch.setattr(convert, "handle_file_tree", fake_tree)
  monkeypatch.setattr(convert.os.path, "exists", lambda p: p.endswith(".png"))
  monkeypatch.setattr(convert.os.path, "isdir", lambda _p: False)

  with pytest.raises(ValueError, match="target file exists"):
    convert.batch_process(r"^\./(.*)\.jpg$", r"./\1.png", lambda _s, _t: None, overwrite=False)


def test_batch_process_creates_parent_when_enabled(monkeypatch):
  seen = {}

  def fake_tree(_root, handle_leaf, handle_exception=None):
    handle_leaf("./a.jpg")

  def fake_exists(path):
    return False

  monkeypatch.setattr(convert, "handle_file_tree", fake_tree)
  monkeypatch.setattr(convert.os.path, "exists", fake_exists)
  monkeypatch.setattr(convert.os.path, "isdir", lambda _p: False)
  monkeypatch.setattr(convert.os, "mkdir", lambda p: seen.setdefault("mkdir", []).append(p))

  calls = []
  convert.batch_process(r"^\./a\.jpg$", "./out/new.png", lambda s, t: calls.append((s, t)), create_dirs=True, commit=True)

  assert seen["mkdir"] == ["./out"]
  assert calls == [("./a.jpg", "./out/new.png")]


def test_run_convert_video_rejects_ppi():
  args = SimpleNamespace(video=True, ratio=None, resize=None, ppi="300", commit=False, delete_original=False)
  with pytest.raises(ValueError, match="not implemented"):
    convert.run_convert("a.mp4", "b.mp4", args)


def test_run_convert_image_invokes_shell_when_commit(monkeypatch):
  seen = {}

  monkeypatch.setattr(convert, "escape_shell_command_list", lambda parts: "CMD " + " ".join(parts))

  class R:
    returncode = 0

  def fake_run(cmd):
    seen["cmd"] = cmd
    return R()

  monkeypatch.setattr(convert, "run_shell_command", fake_run)

  args = SimpleNamespace(video=False, ratio=None, resize="50%", ppi="300", commit=True, delete_original=False)
  convert.run_convert("in.jpg", "out.jpg", args)
  assert seen["cmd"].startswith("CMD magick")


def test_run_convert_deletes_original_on_success(monkeypatch):
  removed = []

  monkeypatch.setattr(convert, "escape_shell_command_list", lambda _parts: "cmd")

  class R:
    returncode = 0

  monkeypatch.setattr(convert, "run_shell_command", lambda _cmd: R())
  monkeypatch.setattr(convert, "absolute_unique_path", lambda p: p)
  monkeypatch.setattr(convert.os, "remove", lambda p: removed.append(p))

  args = SimpleNamespace(video=False, ratio=None, resize=None, ppi=None, commit=True, delete_original=True)
  convert.run_convert("src.jpg", "tgt.jpg", args)
  assert removed == ["src.jpg"]


def test_convert_passes_case_insensitive_flag(monkeypatch):
  seen = {}

  def fake_batch(source, target, process, overwrite=False, create_dirs=False, commit=True):
    seen["flags"] = source.flags
    seen["target"] = target
    seen["overwrite"] = overwrite
    seen["create_dirs"] = create_dirs
    seen["commit"] = commit

  monkeypatch.setattr(convert, "batch_process", fake_batch)

  args = SimpleNamespace(
    source=r"^\./A\.JPG$",
    target="./a.png",
    video=False,
    ppi=None,
    resize=None,
    ratio=None,
    commit=False,
    overwrite=True,
    create_dirs=True,
    delete_original=False,
    case_insensitive=True,
  )
  convert.convert(args)

  assert seen["flags"] & re.IGNORECASE
  assert seen["target"] == "./a.png"
  assert seen["overwrite"] is True
  assert seen["create_dirs"] is True
  assert seen["commit"] is False
