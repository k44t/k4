

from .local import image, convert, containers, rename
import argparse

def main(args=None):
  root_parser = argparse.ArgumentParser(prog="k4")
  root_subs = root_parser.add_subparsers(required=True)
  image.add_command(root_subs)
  convert.add_command(root_subs)
  containers.add_command(root_subs)
  rename.add_command(root_subs)

  args = root_parser.parse_args(args=args)
  args.func(args)

if __name__ == "__main__":
  main()
