import argparse
import socket
import sys

from . import config, db


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gre-tool", description="Local GRE study tracker")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    host = "127.0.0.1"  # loopback only, by design (Spec 01)
    with socket.socket() as s:
        if s.connect_ex((host, args.port)) == 0:
            print(f"gre-tool: port {args.port} is in use; pick another with --port", file=sys.stderr)
            return 1
    try:
        db.open_db(config.data_dir()).close()
    except db.SchemaTooNew as e:
        print(f"gre-tool: {e}", file=sys.stderr)
        return 2
    import uvicorn
    from .main import create_app
    print(f"GRE Study Tool → http://{host}:{args.port}")
    uvicorn.run(create_app(), host=host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
