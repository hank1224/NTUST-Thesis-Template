#!/usr/bin/env python3
"""Package main.tex and thesis/ into a clean ZIP for informal Overleaf preview."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

from tooling.project import REPO_ROOT, repository_path


REQUIRED_FONTS = (
    "thesis/assets/fonts/times/times.ttf",
    "thesis/assets/fonts/times/timesbd.ttf",
    "thesis/assets/fonts/times/timesi.ttf",
    "thesis/assets/fonts/times/timesbi.ttf",
    "thesis/assets/fonts/cjk/kaiu.ttf",
)
IGNORED_FILENAMES = {".DS_Store", "Thumbs.db"}
IGNORED_DIR_NAMES = {"__pycache__"}
FORMS_DIR = Path("thesis/assets/forms")
FORMS_README = Path("thesis/assets/forms/README.md")
FONTS_DIR = Path("thesis/assets/fonts")


def should_skip(rel_path: Path, include_forms: bool) -> bool:
    if any(part in IGNORED_DIR_NAMES for part in rel_path.parts):
        return True
    if rel_path.name in IGNORED_FILENAMES:
        return True
    if rel_path.parent == FONTS_DIR and rel_path.suffix.lower() == ".zip":
        return True
    if not include_forms and FORMS_DIR in rel_path.parents and rel_path != FORMS_README:
        return True
    return False


def collect_files(include_forms: bool) -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = [(REPO_ROOT / "main.tex", "main.tex")]
    thesis_dir = REPO_ROOT / "thesis"
    for path in sorted(thesis_dir.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT)
        if should_skip(rel, include_forms=include_forms):
            continue
        files.append((path, rel.as_posix()))
    files.sort(key=lambda item: item[1])
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a root-level ZIP archive for informal Overleaf preview."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("build/overleaf-upload.zip"),
        help="Output ZIP path (default: build/overleaf-upload.zip).",
    )
    parser.add_argument(
        "--include-forms",
        action="store_true",
        help="Include private files under thesis/assets/forms/ (excluded by default).",
    )
    parser.add_argument(
        "--allow-missing-fonts",
        action="store_true",
        help="Allow packaging even if the five licensed font files are missing.",
    )
    args = parser.parse_args()

    if not (REPO_ROOT / "main.tex").is_file() or not (REPO_ROOT / "thesis").is_dir():
        print("FAIL: Expected main.tex and thesis/ at repository root.", file=sys.stderr)
        return 1

    missing_fonts = [rel for rel in REQUIRED_FONTS if not (REPO_ROOT / rel).is_file()]
    if missing_fonts and not args.allow_missing_fonts:
        print("Required licensed fonts are missing:", file=sys.stderr)
        for rel in missing_fonts:
            print(f"  - {rel}", file=sys.stderr)
        print(
            "See thesis/assets/fonts/README.md, or pass --allow-missing-fonts to package without fonts.",
            file=sys.stderr,
        )
        return 1

    output_path = repository_path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    entries = collect_files(include_forms=args.include_forms)
    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arcname in entries:
            zf.write(src, arcname=arcname)

    size_kb = output_path.stat().st_size / 1024.0
    try:
        display_output = output_path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        display_output = str(output_path)

    forms_note = "included" if args.include_forms else "excluded (default)"
    print(f"Created {display_output} ({len(entries)} files, {size_kb:.1f} KB)")
    print(f"Private forms (thesis/assets/forms/* except README.md): {forms_note}")
    if missing_fonts:
        print(f"Note: packaged without {len(missing_fonts)} missing font file(s).")
    print("Overleaf setup: Main document = main.tex | Compiler = LuaLaTeX | TeX Live = 2025")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
