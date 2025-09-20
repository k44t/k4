

from .local import iso, convert
from . import host
import argparse

def main(args=None):
  root_parser = argparse.ArgumentParser(prog="k44")
  root_subs = root_parser.add_subparsers(required=True)
  iso.add_command(root_subs)
  host.add_command(root_subs)
  convert.add_command(root_subs)

  args = root_parser.parse_args(args=args)
  args.func(args)

if __name__ == "__main__":
  main()