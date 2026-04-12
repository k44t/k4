
import subprocess
import pty
import os
from kpyutils.tree import *
import re

from ..util import *

def add_command(subparsers):
  cmd = subparsers.add_parser("convert", help="batch convert image/video files", description="Batch-convert files discovered by regex. The source regex is matched against the full path yielded during recursive traversal, which normally starts with `./`.")
  cmd.add_argument("--source", required=True, help="a regular expression matching the whole path of the source file (the path always starts with `./`)")
  cmd.add_argument("--target", required=True, help="the full target path. Use back references to the source path have the output file be in the same directory is the input file")
  cmd.add_argument("--video", action="store_true", help="whether the conversion is working on video rather than image")
  cmd.add_argument("--create-dirs", action="store_true", help="whether directories should be created accourding to target.")
  cmd.add_argument("--overwrite", action="store_true", help="whether conversion is allowed to overwrite existing files")
  cmd.add_argument("--ppi", default=None, help="the desired ppi as an integer")
  cmd.add_argument("--resize", default=None, help="the desired size in % (i.e. `15%`) or in pixels (i.e. 160x120)")
  cmd.add_argument("--ratio", default=None, help="the desired aspect ratio (i.e. `16:9`)")
  cmd.add_argument("--commit", action="store_true", help="actually run the conversion")
  cmd.add_argument("--case-insensitive", action="store_true", help="whether the source pattern should match case insensitive")
  cmd.add_argument("--delete-original", action="store_true", help="whether to delete the original file after the conversion (unless the converted file has the same path)")
  cmd.set_defaults(func=convert)




def batch_process(source_pattern, target_pattern, process, overwrite=False, create_dirs=False, commit=True):

  if not isinstance(source_pattern, re.Pattern):
    source_pattern = re.compile(source_pattern)


  def do(path):
    match = source_pattern.match(path)
    if match:
      tgt_path = match.expand(target_pattern)
      if os.path.exists(tgt_path):
        if os.path.isdir(tgt_path):
          raise ValueError(f"target path is directory: {tgt_path}")
        if not overwrite:
          raise ValueError(f"target file exists: {tgt_path}")
        
      parent = os.path.dirname(tgt_path)
      if not os.path.exists(parent):
        if create_dirs:
          if commit:
            os.mkdir(parent)
        else:
          raise ValueError(f"target parent path does not exist: {parent}")
      process(path, tgt_path)

  def handle_exception(ex):
    log_exception(ex)
    return []

  handle_file_tree(".", handle_leaf=do, handle_exception=handle_exception)


def run_convert(src, tgt, args):
  if args.video:
    command = ["ffmpeg"]
    command.extend(["-i", src, "-c:a", "copy"])

    if args.ratio:
      command.extend(["-vf", f"scale=ih*{args.ratio.replace(":", "/")}:ih,setsar=1", tgt])
    
    if args.resize:
      command.extend(["-vf", f"scale={args.resize.replace("x", ":")},setsar=1"])
    if args.ppi:
      raise ValueError("--ppi argument not implemented for videos")
  else:
    command = ["magick"]
    command.append(src)
    if args.ppi:
      command.extend(["-units", "PixelsPerInch", "-density", args.ppi])
    if args.resize:
      command.extend(["-resize", args.resize])
    command.append(tgt)
  
  command = escape_shell_command_list(command)
  print(f"  command: {command}")
  if args.commit:
    result = run_shell_command(command)
    if result.returncode == 0:
      if args.delete_original:
        src = absolute_unique_path(src)
        tgt = absolute_unique_path(tgt)
        if src != tgt:
          print(f"  deleting original: {src}")
          if args.commit:
            os.remove(src)
    else:
      print(f"  ERROR: conversion failed: {result.returncode}")


def convert(args):
  def process(source, target):
    print(f"processing: {source}")
    print(f"  output: {target}")
    run_convert(source, target, args)

  flags = 0
  if args.case_insensitive:
    flags |= re.IGNORECASE
  source = re.compile(args.source, flags=flags)
  
  batch_process(source, args.target, process, overwrite=args.overwrite, create_dirs=args.create_dirs, commit=args.commit)
  
