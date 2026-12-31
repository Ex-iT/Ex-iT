#!/usr/bin/env python3
"""CLI entry point that generates the Ex-iT profile README."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from profile_readme.activity import fetch_activity
from profile_readme.config import BASE_DIR, DEFAULT_OUTPUT, TEMPLATE_PATH, Settings
from profile_readme.env import load_dotenv
from profile_readme.github import FixtureClient, GitHubClient
from profile_readme.render import render_readme


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Generate the profile README.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output README path (default: %(default)s)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Render to stdout instead of writing the output file",
    )
    parser.add_argument(
        "--max-entries",
        type=int,
        default=None,
        help="Maximum number of activity entries to include",
    )
    parser.add_argument(
        "--fixtures",
        type=Path,
        default=None,
        help="Use a local JSON fixture instead of calling the GitHub API",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=TEMPLATE_PATH,
        help="Jinja2 README template path (default: %(default)s)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )
    return parser.parse_args(argv)


def write_atomic(path: Path, content: str) -> None:
    """Atomically write *content* to *path* as UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def main(argv: Sequence[str] | None = None) -> int:
    """Run the README generator and return a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    if args.max_entries is not None and args.max_entries < 1:
        logging.error("--max-entries must be at least 1")
        return 1

    load_dotenv(BASE_DIR / ".env")
    settings = Settings()
    if args.max_entries is not None:
        settings = replace(settings, max_entries=args.max_entries)

    try:
        client = (
            FixtureClient(settings, args.fixtures)
            if args.fixtures is not None
            else GitHubClient(settings)
        )
        activity = fetch_activity(client, settings)
        content = render_readme(activity, args.template)
    except Exception as exc:
        logging.error("Failed to generate README: %s", exc)
        return 1

    if args.dry_run:
        sys.stdout.write(content)
    else:
        try:
            write_atomic(args.output, content)
        except OSError as exc:
            logging.error("Failed to write %s: %s", args.output, exc)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
