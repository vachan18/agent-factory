#!/usr/bin/env python3
"""Create the next numbered architecture decision record (ADR) in a project."""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path


FACTORY_ROOT = Path(__file__).resolve().parents[1]
FACTORY_TEMPLATE = FACTORY_ROOT / "templates" / "adr.md"
ADR_DIR = Path("docs") / "adr"
NUMBERED_ADR = re.compile(r"^(\d{4})-.+\.md$")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Create docs/adr/NNNN-<title>.md in an existing project, numbered after the "
            "highest existing ADR. Uses the project's docs/adr/template.md if it exists, "
            "otherwise the Agent Factory template. Previews by default and never overwrites."
        ),
        epilog='Example: python scripts/new_adr.py C:\\work\\my-app "Use PostgreSQL" --apply',
    )
    parser.add_argument("target", type=Path, help="existing project directory")
    parser.add_argument("title", help="short decision title, for example \"Use PostgreSQL\"")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="create the file (without this flag, only preview it)",
    )
    return parser


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def next_number(adr_dir: Path) -> int:
    if not adr_dir.is_dir():
        return 1
    numbers = [
        int(match.group(1))
        for path in adr_dir.iterdir()
        if (match := NUMBERED_ADR.match(path.name))
    ]
    return max(numbers, default=0) + 1


def fill_template(text: str, number: str, title: str) -> str:
    text = text.replace("# ADR-[number]: [short decision title]", f"# ADR-{number}: {title}", 1)
    text = re.sub(r"^> Status: .*$", "> Status: Proposed  ", text, count=1, flags=re.MULTILINE)
    today = datetime.date.today().isoformat()
    return re.sub(r"^> Date: .*$", f"> Date: {today}  ", text, count=1, flags=re.MULTILINE)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    title = args.title.strip()
    slug = slugify(title)
    if not slug:
        parser.error("title must contain at least one letter or digit")

    target = args.target.expanduser().resolve()
    if not target.is_dir():
        parser.error("target must be an existing project directory")
    if target == FACTORY_ROOT or target.is_relative_to(FACTORY_ROOT):
        parser.error(
            "target must not be the Agent Factory directory or one of its subdirectories"
        )

    adr_dir = target / ADR_DIR
    if not adr_dir.resolve().is_relative_to(target):
        parser.error(f"{ADR_DIR.as_posix()} escapes the target directory")

    number = f"{next_number(adr_dir):04d}"
    relative = (ADR_DIR / f"{number}-{slug}.md").as_posix()

    if not args.apply:
        print(f"WOULD CREATE: {relative}")
        print("Dry run only. Add --apply to create it.")
        return 0

    project_template = adr_dir / "template.md"
    if project_template.is_file():
        source, source_label = project_template, (ADR_DIR / "template.md").as_posix()
    else:
        source, source_label = FACTORY_TEMPLATE, "the Agent Factory template"
    text = fill_template(source.read_text(encoding="utf-8"), number, title)

    adr_dir.mkdir(parents=True, exist_ok=True)
    with (target / relative).open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"CREATED: {relative} (from {source_label})")
    print("Status is Proposed until the decision owner approves it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
