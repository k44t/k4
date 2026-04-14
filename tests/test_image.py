import argparse
from types import SimpleNamespace

from amc.local import image


def test_add_command_registers_image_to_blockdev():
  parser = argparse.ArgumentParser()
  subparsers = parser.add_subparsers(dest="cmd", required=True)
  image.add_command(subparsers)

  args = parser.parse_args(["image", "to-blockdev", "a.iso", "/dev/sdb"])
  assert args.image == "a.iso"
  assert args.device == "/dev/sdb"
  assert args.func is image.to_blockdev


def test_to_blockdev_builds_expected_commands(monkeypatch):
  calls = []

  def fake_run_with_pty(command, print_command=False):
    calls.append(("pty", command, print_command))

  def fake_run(command):
    calls.append(("run", command))

  monkeypatch.setattr(image.os.path, "getsize", lambda path: 123)
  monkeypatch.setattr(image, "run_shell_command_with_pty", fake_run_with_pty)
  monkeypatch.setattr(image, "run_shell_command", fake_run)

  image.to_blockdev(SimpleNamespace(image="/tmp/in.iso", device="/dev/sdb"))

  assert calls[0][0] == "pty"
  assert "dd if='/tmp/in.iso'" in calls[0][1]
  assert "pv -s 123" in calls[0][1]
  assert "dd of='/dev/sdb'" in calls[0][1]
  assert calls[1] == ("run", "sync")
