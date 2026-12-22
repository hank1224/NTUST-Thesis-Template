#!/usr/bin/env python3
"""Check local prerequisites for building the NTUST thesis template."""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from tooling.project import REPO_ROOT


LOCK_FILE = REPO_ROOT / "tooling" / "latex" / "texlive-image.lock"
REQUIRED_FONTS = (
    "thesis/assets/fonts/times/times.ttf",
    "thesis/assets/fonts/times/timesbd.ttf",
    "thesis/assets/fonts/times/timesi.ttf",
    "thesis/assets/fonts/times/timesbi.ttf",
    "thesis/assets/fonts/cjk/kaiu.ttf",
)


def parse_lock_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        try:
            parts = shlex.split(value)
            values[key] = parts[0] if len(parts) == 1 else value.strip("\"'")
        except ValueError:
            values[key] = value.strip("\"'")
    return values


def make_result(name: str, status: str, message: str, details: dict | None = None) -> dict:
    item: dict = {"name": name, "status": status, "message": message}
    if details:
        item["details"] = details
    return item


def check_texlive_lock() -> tuple[dict, str | None]:
    if not LOCK_FILE.is_file():
        return (
            make_result("texlive_lock", "FAIL", f"Missing lock file: {LOCK_FILE.relative_to(REPO_ROOT)}"),
            None,
        )
    data = parse_lock_file(LOCK_FILE)
    image = data.get("THESIS_TEXLIVE_IMAGE", "")
    platform = data.get("THESIS_TEXLIVE_PLATFORM", "")
    if not image or not platform:
        return (
            make_result("texlive_lock", "FAIL", "TeX Live image lock is incomplete (missing image or platform)."),
            None,
        )
    if "@sha256:" not in image:
        return (
            make_result("texlive_lock", "FAIL", f"TeX Live image must be pinned by @sha256 digest: {image}"),
            None,
        )
    return (
        make_result(
            "texlive_lock",
            "OK",
            f"Pinned image configured ({platform}).",
            {"image": image, "platform": platform},
        ),
        image,
    )


def check_root_boundary() -> dict:
    problems: list[str] = []
    if not (REPO_ROOT / "main.tex").is_file():
        problems.append("missing main.tex")
    if not (REPO_ROOT / "thesis").is_dir():
        problems.append("missing thesis/ directory")
    extra_tex = sorted(p.name for p in REPO_ROOT.glob("*.tex") if p.name != "main.tex")
    if extra_tex:
        problems.append(f"unexpected root .tex files: {extra_tex}")
    root_cls = sorted(p.name for p in REPO_ROOT.glob("*.cls"))
    if root_cls:
        problems.append(f"unexpected root .cls files: {root_cls}")

    if problems:
        return make_result("root_boundary", "FAIL", "; ".join(problems))
    return make_result("root_boundary", "OK", "main.tex and thesis/ boundary look clean.")


def check_fonts() -> dict:
    missing: list[str] = []
    empty: list[str] = []
    for rel in REQUIRED_FONTS:
        font_path = REPO_ROOT / rel
        if not font_path.is_file():
            missing.append(rel)
        elif font_path.stat().st_size == 0:
            empty.append(rel)

    if missing or empty:
        parts: list[str] = []
        if missing:
            parts.append(f"missing {len(missing)}/{len(REQUIRED_FONTS)}: {', '.join(missing)}")
        if empty:
            parts.append(f"empty {len(empty)}: {', '.join(empty)}")
        parts.append("See thesis/assets/fonts/README.md.")
        return make_result(
            "fonts",
            "FAIL",
            " ".join(parts),
            {"missing": missing, "empty": empty},
        )
    return make_result("fonts", "OK", f"All {len(REQUIRED_FONTS)} required licensed font files are present.")


def check_docker() -> tuple[list[dict], bool]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return (
            [
                make_result(
                    "docker_cli",
                    "FAIL",
                    "Docker CLI not found in PATH. Install Docker Desktop or Docker Engine.",
                )
            ],
            False,
        )
    results = [make_result("docker_cli", "OK", f"Found docker at {docker_bin}.")]

    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired:
        results.append(
            make_result("docker_daemon", "FAIL", "Timed out waiting for Docker daemon. Is Docker Desktop running?")
        )
        return results, False
    except OSError as exc:
        results.append(make_result("docker_daemon", "FAIL", f"Could not invoke Docker daemon: {exc}"))
        return results, False

    if proc.returncode != 0 or not proc.stdout.strip():
        results.append(
            make_result(
                "docker_daemon",
                "FAIL",
                "Docker daemon is not reachable. Start Docker Desktop / Docker Engine and retry.",
            )
        )
        return results, False

    version = proc.stdout.strip()
    results.append(
        make_result(
            "docker_daemon",
            "OK",
            f"Docker daemon is running (server {version}).",
            {"server_version": version},
        )
    )
    return results, True


def check_image_cache(image: str) -> dict:
    try:
        proc = subprocess.run(
            ["docker", "image", "inspect", image],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return make_result(
            "texlive_image_cache",
            "INFO",
            f"Could not check local image cache ({exc}); first make pdf will pull if needed.",
        )

    if proc.returncode == 0:
        return make_result("texlive_image_cache", "OK", "Pinned TeX Live image is cached locally.")
    return make_result(
        "texlive_image_cache",
        "INFO",
        "Not cached locally yet; will pull automatically on first make pdf.",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnose local NTUST thesis template prerequisites.")
    parser.add_argument("--json", action="store_true", help="Emit results as JSON.")
    args = parser.parse_args()

    results: list[dict] = []
    lock_result, image = check_texlive_lock()
    results.append(lock_result)
    results.append(check_root_boundary())
    results.append(check_fonts())

    docker_results, daemon_ok = check_docker()
    results.extend(docker_results)

    if daemon_ok and image:
        results.append(check_image_cache(image))

    failures = [r for r in results if r["status"] == "FAIL"]
    infos = [r for r in results if r["status"] == "INFO"]

    if args.json:
        payload = {
            "ok": len(failures) == 0,
            "summary": {
                "ok": len(results) - len(failures) - len(infos),
                "info": len(infos),
                "fail": len(failures),
            },
            "checks": results,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[{r['status']}] {r['name']}: {r['message']}")
        if failures:
            print(f"\nDoctor found {len(failures)} blocking issue(s). Fix them before running make pdf.")
        else:
            print("\nDoctor passed. Ready to run make pdf / make check.")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
