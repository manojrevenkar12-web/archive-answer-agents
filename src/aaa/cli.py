"""aaa dev | heldout --confirm | report | check | serve | mcp | ask"""
from __future__ import annotations

import argparse
import json
import sys

from .paths import REPORTS


def _write(name: str, data: dict) -> None:
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / name).write_text(json.dumps(data, indent=1, default=float) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aaa", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dev", help="every design on the development samples")
    h = sub.add_parser("heldout", help="run once on the held-out samples and lock the result")
    h.add_argument("--confirm", action="store_true")
    sub.add_parser("report", help="regenerate README.md and the console data from reports/")
    sub.add_parser("check", help="check the claims and the held-out lock")
    s = sub.add_parser("serve", help="run the HTTP service (uvicorn)")
    s.add_argument("--port", type=int, default=8080)
    sub.add_parser("mcp", help="serve the archive tools over MCP (stdio)")
    a = sub.add_parser("ask", help="answer one question through a design, and print the trajectory")
    a.add_argument("question")
    a.add_argument("--user", default="enterprise", choices=["anonymous", "subscriber", "enterprise"])
    a.add_argument("--design", default="platform")
    args = ap.parse_args(argv)
    if args.cmd == "dev":
        from .lab.study import run_split
        _write("dev.json", run_split("dev"))
    elif args.cmd == "heldout":
        from .lab import lock
        from .lab.study import run_split
        if (REPORTS / "heldout.lock").exists():
            print("held-out already ran; see docs/HELDOUT_LOG.md", file=sys.stderr)
            return 1
        if not args.confirm:
            print("held-out runs once. Re-run with --confirm after configs/evals.yml is final.", file=sys.stderr)
            return 1
        _write("heldout.json", run_split("heldout"))
        lock.write()
    elif args.cmd == "report":
        from .lab.report import render
        render()
    elif args.cmd == "check":
        from .lab.report import check
        return check()
    elif args.cmd == "serve":
        import uvicorn

        uvicorn.run("aaa.service.app:app", host="0.0.0.0", port=args.port)
    elif args.cmd == "mcp":
        from .mcp_server import server
        server().run()
    elif args.cmd == "ask":
        from .service.app import ask_question
        out = ask_question(args.question, args.user, args.design)
        print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
