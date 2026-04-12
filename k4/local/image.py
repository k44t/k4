
import subprocess
import pty
import os

from ..util import *

def add_command(subparsers):
  command = subparsers.add_parser("image", help="transmit an image file (.iso, .img) to some storage device (USB Stick or eMMC). BIOS/EFI can boot both ISO structured images as well as the format of certain .img files")
  iso_subs = command.add_subparsers(required = True)
  to_blockdev_sub = iso_subs.add_parser("to-blockdev")
  to_blockdev_sub.add_argument("image")
  to_blockdev_sub.add_argument("device")
  to_blockdev_sub.set_defaults(func=to_blockdev)


def to_blockdev(args):
  # Get the size of the ISO file in bytes
  print("computing image size...")
  iso_size_bytes = os.path.getsize(args.image)

  print("transmitting iso to raw device...")
  run_shell_command_with_pty(f"dd if='{args.image}' | pv -s {iso_size_bytes} | sudo dd of='{args.device}' bs=4M", print_command=True)
  print("syncing caches...")
  run_shell_command("sync")



