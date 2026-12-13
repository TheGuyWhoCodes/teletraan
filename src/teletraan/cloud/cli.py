"""Terminal commands for the cloud sources, for setup and for testing them on their own."""

import argparse
import sys
import time

from teletraan.cloud import google_auth


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="teletraan")
    sub = parser.add_subparsers(dest="source", required=True)
    google = sub.add_parser("google", help="manage the Google sign-in")
    google.add_argument("action", choices=("login", "logout", "status"))
    google.add_argument("--no-browser", action="store_true", help="print the sign-in URL instead")
    gmail = sub.add_parser("gmail", help="search Gmail (Gmail search syntax works)")
    gmail.add_argument("query", nargs="+")
    gmail.add_argument("-n", "--limit", type=int, default=12)
    args = parser.parse_args(argv)

    try:
        if args.source == "google":
            return _google(args)
        return _gmail(" ".join(args.query), args.limit)
    except google_auth.NotSignedIn as e:
        print(e, file=sys.stderr)
        return 1


def _google(args) -> int:
    if args.action == "login":
        email = google_auth.login(open_browser=not args.no_browser)
        print(f"Signed in as {email}")
    elif args.action == "logout":
        google_auth.logout()
        print("Signed out (token deleted)")
    else:
        email = google_auth.account()
        print(f"Signed in as {email}" if email else "Not signed in")
        print(f"Client file: {google_auth.CLIENT_FILE} "
              f"({'found' if google_auth.CLIENT_FILE.exists() else 'missing'})")
    return 0


def _gmail(query: str, limit: int) -> int:
    from teletraan.cloud.gmail import Gmail

    gmail = Gmail()
    try:
        started = time.monotonic()
        emails = gmail.search(query, limit=limit)
        elapsed = (time.monotonic() - started) * 1000
        for e in emails:
            flag = "●" if e.unread else " "
            print(f"{flag} {e.date.astimezone():%Y-%m-%d %H:%M}  {e.sender[:24]:<24}  {e.subject}")
            print(f"    {e.snippet[:100]}")
        print(f"\n{len(emails)} conversations in {elapsed:.0f} ms")
        return 0
    finally:
        gmail.close()
