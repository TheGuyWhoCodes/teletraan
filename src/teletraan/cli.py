"""The `teletraan` command.

  teletraan            toggle the window (starts the daemon if it isn't running)
  teletraan show       show the window
  teletraan quit       stop the daemon
  teletraan reindex    rebuild the file index from scratch
  teletraan daemon     start the daemon without showing the window

  teletraan google login|logout|status   manage the Google sign-in
  teletraan gmail <query>                test Gmail search from the terminal

Bind `teletraan` to a GNOME custom shortcut. If a daemon is running, this
process just forwards the command over a socket and exits within milliseconds.
"""

import argparse
import sys

from teletraan import ipc

COMMANDS = ("toggle", "show", "quit", "reindex", "daemon")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("google", "gmail"):
        from teletraan.cloud import cli as cloud_cli

        return cloud_cli.main(argv)

    parser = argparse.ArgumentParser(prog="teletraan", description="Raycast-style launcher for Linux")
    parser.add_argument("command", nargs="?", default="toggle", choices=COMMANDS)
    args = parser.parse_args(argv)

    if args.command == "daemon":
        if ipc.send("ping"):
            print("teletraan is already running", file=sys.stderr)
            return 1
    elif ipc.send(args.command, token=ipc.activation_token()):
        return 0
    elif args.command in ("quit", "reindex"):
        print("teletraan is not running", file=sys.stderr)
        return 1

    # No daemon yet: this process becomes it.
    from teletraan.daemon import run

    return run(show=args.command in ("toggle", "show"))


if __name__ == "__main__":
    sys.exit(main())
