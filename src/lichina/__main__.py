"""CLI entrypoint: serve | keygen."""

from __future__ import annotations

import argparse
import logging
import sys

from .crypto import generate_key, load_master_key


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lichina", description="Pseudonymization gateway for LLMs"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    serve = sub.add_parser("serve", help="run the proxy")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument("--log-level", default="info")

    sub.add_parser("keygen", help="generate a LICHINA_KEY value")

    review_cmd = sub.add_parser("review", help="label captured samples for detector quality")
    review_cmd.add_argument("path", help="JSONL produced by LICHINA_CAPTURE")
    sub.add_parser("check", help="verify configuration")

    args = parser.parse_args(argv)

    if args.cmd == "keygen":
        print(generate_key())
        return 0

    if args.cmd == "review":
        from .capture import review

        review(args.path)
        return 0

    if args.cmd == "check":
        from .config import Config

        try:
            cfg = Config.from_env()
            load_master_key(cfg.master_key_b64)
        except Exception as exc:  # noqa: BLE001
            print(f"config error: {exc}", file=sys.stderr)
            return 1
        print(f"ok: upstream={cfg.upstream_url} dossiers={sorted(set(cfg.auth.values()))}")
        return 0

    import uvicorn  # noqa: PLC0415

    from .app import create_app
    from .config import Config

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))
    app = create_app(Config.from_env())
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
