"""CLI server entry point: `python3 -m backend.app.server`."""

from __future__ import annotations

import argparse

import uvicorn

from backend.app.config import load_settings
from backend.app.main import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="漫港 MangaHK Backend Server")
    parser.add_argument("--host", default=None, help="Bind host (overrides MANGAHK_HOST)")
    parser.add_argument("--port", type=int, default=None, help="Bind port (overrides MANGAHK_PORT)")
    parser.add_argument("--log-level", default=None, help="Uvicorn log level (overrides MANGAHK_LOG_LEVEL)")
    args = parser.parse_args()

    settings = load_settings()
    host = args.host or settings.host
    port = args.port or settings.port
    log_level = args.log_level or settings.log_level

    app = create_app(settings)
    uvicorn.run(app, host=host, port=port, log_level=log_level)


if __name__ == "__main__":
    main()
