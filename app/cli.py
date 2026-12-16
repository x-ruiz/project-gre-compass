import argparse
import socket
import sys

from . import config, db


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gre-compass", description="Local GRE study tracker")
    p.add_argument("--port", type=int, default=8000)
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("reset", help="back up, then clear the database")
    r.add_argument("--scope", choices=["logs", "all"], default="logs", help="logs keeps profile and plan; all clears everything")
    r.add_argument("--email", help="with Google sign-in on: reset this account's data instead of the local data")
    r.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = p.parse_args(argv)
    if args.cmd == "reset":
        return _reset(args)
    host = "127.0.0.1"  # loopback only, by design (Spec 01)
    with socket.socket() as s:
        if s.connect_ex((host, args.port)) == 0:
            print(f"gre-compass: port {args.port} is in use; pick another with --port", file=sys.stderr)
            return 1
    import os
    os.environ.setdefault("GRE_BASE_URL", f"http://{host}:{args.port}")
    try:
        if not os.environ.get("GOOGLE_CLIENT_ID"):
            db.open_db(config.data_dir()).close()
    except db.SchemaTooNew as e:
        print(f"gre-compass: {e}", file=sys.stderr)
        return 2
    import uvicorn
    from .main import create_app
    print(f"GRE Compass → http://{host}:{args.port}")
    uvicorn.run(create_app(), host=host, port=args.port, log_level="warning")
    return 0



def _reset(args) -> int:
    data = config.data_dir()
    if args.email:
        from .tenancy import Tenants
        data = Tenants(data, True).dir_for_email(args.email)
        if data is None:
            print(f"gre-compass: no account for {args.email}", file=sys.stderr)
            return 1
    conn = db.open_db(data)
    what = "logged data (profile and plan are kept)" if args.scope == "logs" else "EVERYTHING (profile, plans, logs)"
    if not args.yes and input(f"Reset {what} in {data}? A backup is written first. Type RESET to continue: ") != "RESET":
        print("gre-compass: cancelled", file=sys.stderr)
        return 1
    dest = db.reset(conn, data, args.scope)
    print(f"gre-compass: reset {args.scope}. Backup: {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
