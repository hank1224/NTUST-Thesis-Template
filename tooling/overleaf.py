#!/usr/bin/env python3
"""Package main.tex and thesis/ into a clean ZIP for free-tier Overleaf upload."""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from tooling.doctor import (
    REQUIRED_FONTS,
    find_exact_case_match,
    has_valid_font_header,
)
from tooling.project import REPO_ROOT, repository_path


# Official Overleaf project upload limits (docs.overleaf.com/managing-projects-and-files/uploading-a-project)
OVERLEAF_MAX_FILE_BYTES = 50 * 1024 * 1024   # 50 MB per file
OVERLEAF_MAX_UPLOAD_FILES = 180              # 180 files per ZIP upload
OVERLEAF_MAX_TEXT_BYTES = 7 * 1024 * 1024    # 7 MB plain-text / LaTeX source per ZIP

PLAIN_TEXT_EXTENSIONS = {
    ".tex", ".cls", ".sty", ".bib", ".bst", ".md", ".txt", ".cfg", ".def", ".bbx", ".cbx",
}
IGNORED_FILENAMES = {".DS_Store", "Thumbs.db"}
IGNORED_DIR_NAMES = {"__pycache__"}
FORMS_DIR = Path("thesis/assets/forms")
FORMS_README = Path("thesis/assets/forms/README.md")
FONTS_DIR = Path("thesis/assets/fonts")

FORM_MACRO_RE = re.compile(
    r"\\NTUST(Recommendation|Approval)File\{([^}]*)\}"
)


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


def collect_files(repo_root: Path, include_forms: bool) -> List[Tuple[Path, str]]:
    files: List[Tuple[Path, str]] = [(repo_root / "main.tex", "main.tex")]
    thesis_dir = repo_root / "thesis"
    for path in sorted(thesis_dir.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(repo_root)
        if should_skip(rel, include_forms=include_forms):
            continue
        files.append((path, rel.as_posix()))
    files.sort(key=lambda item: item[1])
    return files


def validate_fonts(repo_root: Path) -> Tuple[List[str], Dict[str, str], List[str]]:
    missing: List[str] = []
    case_mismatches: Dict[str, str] = {}
    invalid: List[str] = []
    for rel in REQUIRED_FONTS:
        font_path = repo_root / rel
        exact_ok, actual_name = find_exact_case_match(font_path)
        if not exact_ok:
            if actual_name:
                case_mismatches[rel] = actual_name
            else:
                missing.append(rel)
            continue
        if font_path.stat().st_size == 0 or not has_valid_font_header(font_path):
            invalid.append(rel)
    return missing, case_mismatches, invalid


def detect_configured_forms(repo_root: Path) -> List[str]:
    meta_path = repo_root / "thesis" / "config" / "metadata.tex"
    if not meta_path.is_file():
        return []
    configured: List[str] = []
    for raw_line in meta_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("%", 1)[0]
        for match in FORM_MACRO_RE.finditer(line):
            value = match.group(2).strip()
            if value:
                configured.append(value)
    return configured


def validate_overleaf_limits(
    entries: Sequence[Tuple[Path, str]],
) -> Tuple[List[str], Dict[str, Any]]:
    errors: List[str] = []
    oversized_files: List[Dict[str, Any]] = []
    total_text_bytes = 0

    for src, arcname in entries:
        size = src.stat().st_size
        if size > OVERLEAF_MAX_FILE_BYTES:
            oversized_files.append({"path": arcname, "size_bytes": size})
            errors.append(
                f"File exceeds Overleaf's 50 MB per-file limit: {arcname} ({size / (1024 * 1024):.1f} MB)."
            )
        if src.suffix.lower() in PLAIN_TEXT_EXTENSIONS:
            total_text_bytes += size

    if len(entries) > OVERLEAF_MAX_UPLOAD_FILES:
        errors.append(
            f"Archive has {len(entries)} files, exceeding Overleaf's {OVERLEAF_MAX_UPLOAD_FILES}-file upload limit."
        )

    if total_text_bytes > OVERLEAF_MAX_TEXT_BYTES:
        errors.append(
            f"Plain-text/LaTeX files total {total_text_bytes / (1024 * 1024):.2f} MB, "
            f"exceeding Overleaf's 7 MB limit."
        )

    usage = {
        "file_count": len(entries),
        "max_files": OVERLEAF_MAX_UPLOAD_FILES,
        "plain_text_bytes": total_text_bytes,
        "max_plain_text_bytes": OVERLEAF_MAX_TEXT_BYTES,
        "max_file_bytes": OVERLEAF_MAX_FILE_BYTES,
        "oversized_files": oversized_files,
    }
    return errors, usage


def build_overleaf_zip(
    repo_root: Path = REPO_ROOT,
    output: Path = Path("build/overleaf-upload.zip"),
    include_forms: bool = False,
    allow_missing_fonts: bool = False,
) -> Tuple[int, Dict[str, Any]]:
    if not (repo_root / "main.tex").is_file() or not (repo_root / "thesis").is_dir():
        return 1, {
            "ok": False,
            "errors": ["Expected main.tex and thesis/ at repository root."],
        }

    missing_fonts, case_mismatches, invalid_fonts = validate_fonts(repo_root)
    font_errors: List[str] = []
    if case_mismatches:
        for rel, actual in case_mismatches.items():
            font_errors.append(
                f"Font filename case mismatch (Overleaf Linux is case-sensitive): expected '{rel}', found '{actual}'."
            )
    if invalid_fonts:
        font_errors.append(f"Empty or invalid font file(s): {', '.join(invalid_fonts)}.")
    if missing_fonts and not allow_missing_fonts:
        font_errors.append(
            "Required licensed fonts are missing: "
            + ", ".join(missing_fonts)
            + ". See thesis/assets/fonts/README.md, or pass --allow-missing-fonts."
        )
    if font_errors:
        return 1, {"ok": False, "errors": font_errors}

    entries = collect_files(repo_root=repo_root, include_forms=include_forms)
    limit_errors, limits_usage = validate_overleaf_limits(entries)
    if limit_errors:
        return 1, {
            "ok": False,
            "errors": limit_errors,
            "limits_usage": limits_usage,
        }

    output_path = output if output.is_absolute() else repo_root / output
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arcname in entries:
            zf.write(src, arcname=arcname)

    size_bytes = output_path.stat().st_size
    try:
        display_output = output_path.relative_to(repo_root).as_posix()
    except ValueError:
        display_output = str(output_path)

    warnings: List[str] = []
    if missing_fonts:
        warnings.append(
            f"Packaged without {len(missing_fonts)} missing font file(s); upload them to thesis/assets/fonts/ in Overleaf before compiling."
        )
    configured_forms = detect_configured_forms(repo_root)
    if configured_forms and not include_forms:
        warnings.append(
            "metadata.tex references signed form file(s) ("
            + ", ".join(configured_forms)
            + "), which are excluded by default for privacy; Overleaf will render placeholder pages unless --include-forms is passed."
        )

    payload: Dict[str, Any] = {
        "ok": True,
        "output_path": display_output,
        "file_count": len(entries),
        "size_bytes": size_bytes,
        "private_forms_included": include_forms,
        "limits_usage": limits_usage,
        "warnings": warnings,
        "overleaf_setup": {
            "upload_action": "New Project -> Upload Project",
            "main_document": "main.tex",
            "compiler": "LuaLaTeX",
            "texlive_version": "2025",
        },
    }
    return 0, payload


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a root-level ZIP archive for free-tier Overleaf upload."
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
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print structured JSON result to stdout.",
    )
    args = parser.parse_args(argv)

    code, payload = build_overleaf_zip(
        repo_root=REPO_ROOT,
        output=repository_path(args.output),
        include_forms=args.include_forms,
        allow_missing_fonts=args.allow_missing_fonts,
    )

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return code

    if code != 0:
        for err in payload.get("errors", []):
            print(f"FAIL: {err}", file=sys.stderr)
        return code

    size_kb = payload["size_bytes"] / 1024.0
    forms_note = "included" if payload["private_forms_included"] else "excluded (default)"
    print(f"Created {payload['output_path']} ({payload['file_count']} files, {size_kb:.1f} KB)")
    print(f"Private forms (thesis/assets/forms/* except README.md): {forms_note}")
    for warn in payload["warnings"]:
        print(f"[NOTE] {warn}")
    setup = payload["overleaf_setup"]
    print(
        f"Overleaf setup: {setup['upload_action']} | "
        f"Main document = {setup['main_document']} | "
        f"Compiler = {setup['compiler']} | TeX Live = {setup['texlive_version']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
