"""CLI entrypoint for Safari Base."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from safari_base.app import SafariBaseApp
from safari_core.cli_version import version_string

__all__ = ["build_import_parser", "build_parser", "main", "parse_args"]

IMPORT_COMMAND = "import-contacts"
FILE_COMMAND = "file"


def _version_string() -> str:
    return version_string()


def build_parser() -> argparse.ArgumentParser:
    """Build the Safari Base CLI parser."""

    parser = argparse.ArgumentParser(
        prog="safari-base",
        description=(
            "Safari Base: a dBase III Plus-style command line over .dbf tables. "
            f"Also: safari-base {FILE_COMMAND} [TABLE] (the card file) and "
            f"safari-base {IMPORT_COMMAND} CSV (see --help on each)."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_version_string()}",
    )
    parser.add_argument(
        "table",
        nargs="?",
        help=(
            "A .dbf table to open (its folder becomes the working folder), "
            "or a folder. Default: the Safari data folder."
        ),
    )
    return parser


def build_import_parser() -> argparse.ArgumentParser:
    """Parser for ``safari-base import-contacts``."""

    parser = argparse.ArgumentParser(
        prog=f"safari-base {IMPORT_COMMAND}",
        description=(
            "Import a Google Contacts CSV export into a dBase III table "
            "(one-time import; no sync)."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("csv", help="Google Contacts export (contacts.csv).")
    parser.add_argument(
        "--table",
        help="Table to create (default: contacts.dbf in the Safari data folder).",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Overwrite the table if it already exists.",
    )
    return parser


def _import_contacts(argv: list[str]) -> int:
    from safari_base.contacts_import import import_google_contacts

    args = build_import_parser().parse_args(argv)
    table = Path(args.table).resolve() if args.table else None
    try:
        report = import_google_contacts(Path(args.csv), table, replace=args.replace)
    except FileExistsError as exc:
        print(f"{exc}. Use --replace to overwrite it.", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"File not found: {exc.filename}", file=sys.stderr)
        return 1
    print(report.summary())
    print(f"Table: {report.table}")
    return 0


def _run_file(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=f"safari-base {FILE_COMMAND}",
        description="Safari File: a simple card file for your contacts (or any .dbf table).",
        allow_abbrev=False,
    )
    parser.add_argument(
        "table",
        nargs="?",
        help="Table to open (default: contacts.dbf in the Safari data folder).",
    )
    args = parser.parse_args(argv)
    from safari_base.file.app import SafariFileApp

    SafariFileApp(Path(args.table).resolve() if args.table else None).run()
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse CLI arguments."""

    return build_parser().parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Launch Safari Base."""

    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [IMPORT_COMMAND]:
        return _import_contacts(arguments[1:])
    if arguments[:1] == [FILE_COMMAND]:
        return _run_file(arguments[1:])
    args = parse_args(arguments)
    work_dir, use = _resolve_target(args.table)
    SafariBaseApp(work_dir, use).run()
    return 0


def _resolve_target(target: str | None) -> tuple[Path | None, str | None]:
    """(working folder, table to USE) for the optional command-line argument."""
    if not target:
        return None, None
    path = Path(target).expanduser().resolve()
    if path.is_dir():
        return path, None
    if path.suffix.lower() != ".dbf":
        path = path.with_suffix(".dbf")
    if not path.exists():
        raise SystemExit(f"safari-base: no such table: {path}")
    return path.parent, path.stem
