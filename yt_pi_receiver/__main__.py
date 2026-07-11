from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from yt_pi_receiver.config import load_config
from yt_pi_receiver.server import start_app


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Music Desktop → Raspberry Pi receiver")
    parser.add_argument("--config", type=Path, default=None, help="Path to config.toml")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    config = load_config(args.config)
    if args.host:
        config.host = args.host
    if args.port:
        config.port = args.port

    async def _run() -> None:
        runner = await start_app(config)
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
