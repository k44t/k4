
import subprocess
import pty
import os

from ..util import *

def add_command(subparsers):
  iso = subparsers.add_parser("iso")
  iso_subs = iso.add_subparsers(required = True)
  to_blockdev = iso_subs.add_parser("to-blockdev")
  to_blockdev.add_argument("--iso", required=True)
  to_blockdev.add_argument("--device", required=True)
  to_blockdev.set_defaults(func=to_blockdev)


def to_blockdev(args):

  # Get the size of the ISO file in bytes
  print("computing iso size...")
  iso_size_bytes = os.path.getsize(args.iso)

  print("transmitting iso to raw device...")
  run_shell_command_with_pty(f"dd if={args.iso} | pv -s {iso_size_bytes} | sudo dd of={args.device} bs=4M")
  print("committing...")
  run_shell_command("sync", shell=True)



