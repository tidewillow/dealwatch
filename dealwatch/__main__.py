"""Command-line entry point: python -m dealwatch."""

import argparse
import logging
import sys
from threading import Event, Thread

import yaml

from .config import load_config
from .watcher import run_loop, run_once


def _positive_integer(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive integer") from None
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="Watch forum deals and serve a local web UI.")
    parser.add_argument("--config", default="config.yaml", help="YAML config path (default: config.yaml)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--once", action="store_true", help="Poll once, then exit")
    modes.add_argument("--interval", type=_positive_integer, metavar="N", help="Poll every N seconds without a web UI")
    modes.add_argument("--ui-only", action="store_true", help="Serve only the web UI (manual refresh is available)")
    parser.add_argument("--host", default="127.0.0.1", help="Web UI bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=_positive_integer, default=8000, help="Web UI port (default: 8000)")
    args = parser.parse_args(argv)
    if args.port > 65535:
        parser.error("port must be between 1 and 65535")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    try:
        config = load_config(args.config)
    except (ValueError, OSError, yaml.YAMLError):
        parser.error("Could not load configuration; check the YAML structure, source types, paths, and interval")

    try:
        if args.once:
            run_once(config)
            return 0
        if args.interval is not None:
            config["poll_interval_seconds"] = args.interval
            run_loop(config)
            return 0

        import uvicorn

        from .web import create_app

        app = create_app(config)
        stop = Event()
        worker = None
        if not args.ui_only:
            worker = Thread(target=run_loop, args=(config, stop), name="dealwatch-poller", daemon=True)
            worker.start()
        try:
            uvicorn.run(app, host=args.host, port=args.port, log_config=None)
        finally:
            stop.set()
            if worker is not None:
                worker.join(timeout=1)
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Stopping dealwatch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
