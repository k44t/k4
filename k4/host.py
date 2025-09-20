import argparse


def add_command(subparsers):
  cmd = subparsers.add_parser("host")
  cmd_subs = cmd.add_subparsers(required = True)
  add_vm_command(cmd_subs)



def add_vm_command(subparsers):
  cmd = subparsers.add_parser("vm")
  subs = cmd.add_subparsers(required = True)

  add_vm_create_command(subs)


def create_vm(args):
  print(f"connecting to host: {args.hostname}")
  print("creating vm")

host_parser = argparse.ArgumentParser(add_help=False)
host_parser.add_argument("--hostname", required=True)

def add_vm_create_command(subparsers):
  cmd = subparsers.add_parser("create", parents=[host_parser])
  cmd.set_defaults(func=create_vm)



