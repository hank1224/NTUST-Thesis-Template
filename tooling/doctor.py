#!/usr/bin/env python3
"""Cross-platform prerequisite diagnostics for NTUST-Thesis-Template."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from tooling.project import REPO_ROOT


SCHEMA_VERSION = 1
LOCK_FILE = REPO_ROOT / "tooling" / "latex" / "texlive-image.lock"
LF_SENSITIVE_FILES = (
    "tooling/latex/run-in-docker.sh",
    "tooling/latex/build-in-container.sh",
    "tooling/latex/texlive-image.lock",
)
REQUIRED_FONTS = (
    "thesis/assets/fonts/times/times.ttf",
    "thesis/assets/fonts/times/timesbd.ttf",
    "thesis/assets/fonts/times/timesi.ttf",
    "thesis/assets/fonts/times/timesbi.ttf",
    "thesis/assets/fonts/cjk/kaiu.ttf",
)
VALID_FONT_MAGICS = (
    b"\x00\x01\x00\x00",  # TrueType
    b"OTTO",              # OpenType CFF
    b"true",              # Apple TrueType
    b"ttcf",              # TrueType Collection
)


def is_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    proc_version = Path("/proc/version")
    if proc_version.is_file():
        try:
            text = proc_version.read_text(encoding="utf-8", errors="replace").lower()
            return "microsoft" in text or "wsl" in text
        except OSError:
            return False
    return False


def bounded_command(
    command: Sequence[str],
    timeout: int = 8,
    limit: int = 4000,
) -> Dict[str, Any]:
    """Run a subprocess with process-group timeout and bounded output."""
    try:
        process = subprocess.Popen(
            list(command),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        return {"returncode": 127, "stdout": "", "stderr": str(exc), "timed_out": False}

    tails: Dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}

    def drain(stream: Any, key: str) -> None:
        if stream is None:
            return
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    return
                tails[key].extend(chunk)
                if len(tails[key]) > limit:
                    del tails[key][:-limit]
        finally:
            stream.close()

    threads = [
        threading.Thread(target=drain, args=(process.stdout, "stdout"), daemon=True),
        threading.Thread(target=drain, args=(process.stderr, "stderr"), daemon=True),
    ]
    for thread in threads:
        thread.start()

    timed_out = False
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except (ProcessLookupError, OSError):
            pass
        process.wait()
        returncode = 124

    for thread in threads:
        thread.join(timeout=3)

    return {
        "returncode": returncode,
        "stdout": tails["stdout"].decode("utf-8", errors="replace"),
        "stderr": tails["stderr"].decode("utf-8", errors="replace"),
        "timed_out": timed_out,
    }


def make_check(
    check_id: str,
    status: str,
    required: bool,
    message: str,
    remediation: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "id": check_id,
        "status": status,
        "required": required,
        "message": message,
    }
    if remediation:
        item["remediation"] = remediation
    if details:
        item["details"] = details
    return item


def parse_lock_file(path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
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


def has_valid_font_header(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            header = fh.read(4)
        return len(header) == 4 and header in VALID_FONT_MAGICS
    except OSError:
        return False


def find_exact_case_match(path: Path) -> Tuple[bool, Optional[str]]:
    """Return (exact_match, actual_name_if_case_mismatch)."""
    parent = path.parent
    if not parent.is_dir():
        return False, None
    expected = path.name
    expected_lower = expected.lower()
    actual_mismatch: Optional[str] = None
    try:
        for entry in parent.iterdir():
            if entry.name == expected and entry.is_file():
                return True, None
            if entry.name.lower() == expected_lower and entry.is_file():
                actual_mismatch = entry.name
    except OSError:
        return False, None
    return False, actual_mismatch


def detect_windows_font_sources(missing_rel_paths: Sequence[str]) -> Dict[str, str]:
    """Detect legally installed Windows font files on Windows or WSL2 hosts."""
    candidates: List[Path] = []
    if os.name == "nt":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        candidates.append(Path(windir) / "Fonts")
    elif is_wsl():
        candidates.append(Path("/mnt/c/Windows/Fonts"))

    found: Dict[str, str] = {}
    for font_dir in candidates:
        if not font_dir.is_dir():
            continue
        try:
            by_lower = {p.name.lower(): p for p in font_dir.iterdir() if p.is_file()}
        except OSError:
            continue
        for rel in missing_rel_paths:
            name = Path(rel).name.lower()
            if name in by_lower and rel not in found:
                found[rel] = str(by_lower[name])
    return found


def check_python_runtime() -> Dict[str, Any]:
    ver = sys.version_info
    ver_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    if ver < (3, 9):
        return make_check(
            "python_runtime",
            "FAIL",
            True,
            f"Python {ver_str} is unsupported; Python 3.9+ is required.",
            remediation="Install Python 3.9 or newer and invoke with python3 / py -3.",
            details={"version": ver_str, "executable": sys.executable},
        )
    return make_check(
        "python_runtime",
        "OK",
        True,
        f"Python {ver_str} ({sys.executable}).",
        details={"version": ver_str, "executable": sys.executable},
    )


def check_host_tools() -> Dict[str, Any]:
    make_bin = shutil.which("make")
    bash_bin = shutil.which("bash")
    details = {"make": make_bin, "bash": bash_bin}

    missing: List[str] = []
    if not make_bin:
        missing.append("make")
    if not bash_bin:
        missing.append("bash")

    if not missing:
        return make_check("host_tools", "OK", False, "Found make and bash.", details=details)

    if os.name == "nt":
        remediation = (
            "You can run 'python -m tooling.doctor' and 'python -m tooling.overleaf' directly in PowerShell. "
            "For 'make pdf' / 'make check', run inside WSL2 or Git Bash with GNU make installed."
        )
    else:
        remediation = f"Install missing host tool(s): {', '.join(missing)}."
    return make_check(
        "host_tools",
        "INFO",
        False,
        f"Optional host wrapper tool(s) not in PATH: {', '.join(missing)}.",
        remediation=remediation,
        details=details,
    )


def check_line_endings(repo_root: Path) -> Dict[str, Any]:
    crlf_files: List[str] = []
    for rel in LF_SENSITIVE_FILES:
        path = repo_root / rel
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\r\n" in data:
            crlf_files.append(rel)

    if crlf_files:
        return make_check(
            "line_endings",
            "FAIL",
            True,
            f"CRLF line endings detected in container script/lockfile: {', '.join(crlf_files)}.",
            remediation=(
                "Convert these files to LF (Unix) line endings, or run "
                "'git config core.autocrlf false && git checkout -- tooling/latex/'."
            ),
            details={"crlf_files": crlf_files},
        )
    return make_check(
        "line_endings",
        "OK",
        True,
        "Container scripts and lockfile use LF line endings.",
    )


def check_texlive_lock(repo_root: Path) -> Tuple[Dict[str, Any], Optional[str], Optional[str]]:
    lock_file = repo_root / "tooling" / "latex" / "texlive-image.lock"
    if not lock_file.is_file():
        return (
            make_check(
                "texlive_lock",
                "FAIL",
                True,
                f"Missing lock file: {lock_file.relative_to(repo_root).as_posix()}",
                remediation="Restore tooling/latex/texlive-image.lock from the repository.",
            ),
            None,
            None,
        )
    data = parse_lock_file(lock_file)
    image = data.get("THESIS_TEXLIVE_IMAGE", "")
    plat = data.get("THESIS_TEXLIVE_PLATFORM", "")
    if not image or not plat:
        return (
            make_check(
                "texlive_lock",
                "FAIL",
                True,
                "TeX Live image lock is incomplete (missing image or platform).",
                remediation="Ensure THESIS_TEXLIVE_IMAGE and THESIS_TEXLIVE_PLATFORM are set in tooling/latex/texlive-image.lock.",
            ),
            None,
            None,
        )
    if "@sha256:" not in image:
        return (
            make_check(
                "texlive_lock",
                "FAIL",
                True,
                f"TeX Live image must be pinned by @sha256 digest: {image}",
                remediation="Pin THESIS_TEXLIVE_IMAGE with an explicit @sha256 digest.",
            ),
            None,
            None,
        )
    return (
        make_check(
            "texlive_lock",
            "OK",
            True,
            f"Pinned TeX Live image configured ({plat}).",
            details={"image": image, "platform": plat},
        ),
        image,
        plat,
    )


def check_root_boundary(repo_root: Path) -> Dict[str, Any]:
    problems: List[str] = []
    if not (repo_root / "main.tex").is_file():
        problems.append("missing main.tex")
    if not (repo_root / "thesis").is_dir():
        problems.append("missing thesis/ directory")
    extra_tex = sorted(p.name for p in repo_root.glob("*.tex") if p.name != "main.tex")
    if extra_tex:
        problems.append(f"unexpected root .tex files: {extra_tex}")
    root_cls = sorted(p.name for p in repo_root.glob("*.cls"))
    if root_cls:
        problems.append(f"unexpected root .cls files: {root_cls}")

    if problems:
        return make_check(
            "root_boundary",
            "FAIL",
            True,
            "; ".join(problems),
            remediation="Keep only main.tex at the repository root and move all LaTeX files under thesis/.",
            details={"problems": problems},
        )
    return make_check(
        "root_boundary",
        "OK",
        True,
        "main.tex and thesis/ compile boundary look clean.",
    )


def check_fonts(repo_root: Path) -> Dict[str, Any]:
    missing: List[str] = []
    case_mismatches: Dict[str, str] = {}
    empty: List[str] = []
    invalid_header: List[str] = []

    for rel in REQUIRED_FONTS:
        font_path = repo_root / rel
        exact_ok, actual_name = find_exact_case_match(font_path)
        if not exact_ok:
            if actual_name:
                case_mismatches[rel] = actual_name
            else:
                missing.append(rel)
            continue
        if font_path.stat().st_size == 0:
            empty.append(rel)
        elif not has_valid_font_header(font_path):
            invalid_header.append(rel)

    if missing or case_mismatches or empty or invalid_header:
        parts: List[str] = []
        if missing:
            parts.append(f"missing {len(missing)}/{len(REQUIRED_FONTS)}: {', '.join(missing)}")
        if case_mismatches:
            desc = ", ".join(f"{rel} (found '{actual}')" for rel, actual in case_mismatches.items())
            parts.append(f"wrong filename case (Linux/Docker is case-sensitive): {desc}")
        if empty:
            parts.append(f"empty file(s): {', '.join(empty)}")
        if invalid_header:
            parts.append(f"invalid TTF/OTF header: {', '.join(invalid_header)}")

        details: Dict[str, Any] = {
            "missing": missing,
            "case_mismatches": case_mismatches,
            "empty": empty,
            "invalid_header": invalid_header,
        }
        detected = detect_windows_font_sources(missing) if missing else {}
        if detected:
            details["detected_windows_sources"] = detected

        remediation_parts: List[str] = []
        if case_mismatches:
            remediation_parts.append("Rename mismatched font files to exact lowercase names.")
        if missing or empty or invalid_header:
            remediation_parts.append(
                "Copy the five legally licensed Windows font files (times.ttf, timesbd.ttf, timesi.ttf, timesbi.ttf, kaiu.ttf) "
                "following thesis/assets/fonts/README.md."
            )
        return make_check(
            "fonts",
            "FAIL",
            True,
            " ".join(parts),
            remediation=" ".join(remediation_parts),
            details=details,
        )

    return make_check(
        "fonts",
        "OK",
        True,
        f"All {len(REQUIRED_FONTS)} required licensed font files are present with exact lowercase names and valid headers.",
    )


def check_docker(
    image: Optional[str],
    target_platform: Optional[str],
    deep: bool,
) -> List[Dict[str, Any]]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return [
            make_check(
                "docker_cli",
                "FAIL",
                True,
                "Docker CLI not found in PATH.",
                remediation="Install Docker Desktop (Windows/macOS) or Docker Engine (Linux).",
            )
        ]

    results = [
        make_check(
            "docker_cli",
            "OK",
            True,
            f"Found docker at {docker_bin}.",
            details={"path": docker_bin},
        )
    ]

    info_res = bounded_command(
        [docker_bin, "info", "--format", "{{.ServerVersion}}|{{.OSType}}|{{.Architecture}}"],
        timeout=8,
    )
    if info_res["timed_out"]:
        results.append(
            make_check(
                "docker_daemon",
                "FAIL",
                True,
                "Timed out waiting for Docker daemon.",
                remediation="Start or restart Docker Desktop / Docker Engine and retry.",
            )
        )
        return results

    if info_res["returncode"] != 0 or not info_res["stdout"].strip():
        stderr_lower = info_res["stderr"].lower()
        if "permission denied" in stderr_lower:
            remediation = (
                "Your user cannot access the Docker socket. Add your user to the 'docker' group "
                "(e.g. 'sudo usermod -aG docker $USER' and re-login) or start rootless Docker."
            )
        else:
            remediation = "Start Docker Desktop / Docker Engine and retry."
        results.append(
            make_check(
                "docker_daemon",
                "FAIL",
                True,
                "Docker daemon is not reachable.",
                remediation=remediation,
                details={"stderr": info_res["stderr"].strip()[:300]},
            )
        )
        return results

    raw_parts = info_res["stdout"].strip().splitlines()[0].split("|")
    server_version = raw_parts[0] if len(raw_parts) > 0 else "unknown"
    os_type = (raw_parts[1] if len(raw_parts) > 1 else "unknown").lower()
    arch = (raw_parts[2] if len(raw_parts) > 2 else "unknown").lower()

    if os_type != "linux":
        results.append(
            make_check(
                "docker_daemon",
                "FAIL",
                True,
                f"Docker daemon is running in '{os_type}' container mode (expected 'linux').",
                remediation="Switch Docker Desktop to Linux containers ('Switch to Linux containers...').",
                details={"server_version": server_version, "os_type": os_type, "architecture": arch},
            )
        )
        return results

    results.append(
        make_check(
            "docker_daemon",
            "OK",
            True,
            f"Docker daemon is running (server {server_version}, {os_type}/{arch}).",
            details={"server_version": server_version, "os_type": os_type, "architecture": arch},
        )
    )

    is_native_amd64 = arch in {"x86_64", "amd64"}
    is_arm = arch in {"aarch64", "arm64"}
    image_cached = False

    if image:
        inspect_res = bounded_command([docker_bin, "image", "inspect", image], timeout=8)
        image_cached = inspect_res["returncode"] == 0

    if is_native_amd64:
        platform_msg = f"Native {target_platform or 'linux/amd64'} container execution supported."
        platform_mode = "native"
    elif is_arm:
        platform_msg = (
            f"ARM host ({arch}) detected; {target_platform or 'linux/amd64'} runs via Docker emulation "
            "(Rosetta/QEMU)."
        )
        platform_mode = "emulated"
    else:
        platform_msg = f"Docker architecture '{arch}' detected; target platform is {target_platform or 'linux/amd64'}."
        platform_mode = "other"

    if deep and image and target_platform and image_cached:
        smoke_res = bounded_command(
            [docker_bin, "run", "--rm", "--platform", target_platform, image, "true"],
            timeout=20,
        )
        if smoke_res["returncode"] != 0:
            results.append(
                make_check(
                    "docker_platform",
                    "FAIL",
                    True,
                    f"Failed to run a {target_platform} container smoke test.",
                    remediation="Enable Rosetta / QEMU linux/amd64 emulation in Docker Desktop or binfmt_misc on Linux.",
                    details={"mode": platform_mode, "stderr": smoke_res["stderr"].strip()[:300]},
                )
            )
        else:
            results.append(
                make_check(
                    "docker_platform",
                    "OK",
                    True,
                    f"{platform_msg} Smoke test passed.",
                    details={"mode": platform_mode, "architecture": arch, "deep_verified": True},
                )
            )
    else:
        results.append(
            make_check(
                "docker_platform",
                "OK",
                True,
                platform_msg,
                details={"mode": platform_mode, "architecture": arch, "deep_verified": False},
            )
        )

    if image:
        if image_cached:
            results.append(
                make_check(
                    "texlive_image_cache",
                    "OK",
                    False,
                    "Pinned TeX Live image is cached locally.",
                )
            )
        else:
            results.append(
                make_check(
                    "texlive_image_cache",
                    "INFO",
                    False,
                    "Pinned TeX Live image is not cached locally yet; first 'make pdf' will pull it automatically.",
                )
            )

    return results


def check_build_writable(repo_root: Path) -> Dict[str, Any]:
    target = repo_root / "build" if (repo_root / "build").is_dir() else repo_root
    try:
        with tempfile.NamedTemporaryFile(dir=target, prefix=".doctor-write-test-", delete=True):
            pass
    except OSError as exc:
        return make_check(
            "build_writable",
            "FAIL",
            True,
            f"Cannot write to {target}: {exc}",
            remediation="Ensure your user has write permissions to the repository directory.",
        )
    return make_check(
        "build_writable",
        "OK",
        True,
        "Repository build output path is writable.",
    )


def run_doctor(repo_root: Path = REPO_ROOT, deep: bool = False) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    checks.append(check_python_runtime())
    checks.append(check_host_tools())
    checks.append(check_line_endings(repo_root))

    lock_check, image, target_platform = check_texlive_lock(repo_root)
    checks.append(lock_check)
    checks.append(check_root_boundary(repo_root))
    checks.append(check_fonts(repo_root))
    checks.extend(check_docker(image=image, target_platform=target_platform, deep=deep))
    checks.append(check_build_writable(repo_root))

    failures = [c for c in checks if c["status"] == "FAIL"]
    infos = [c for c in checks if c["status"] == "INFO"]
    oks = [c for c in checks if c["status"] == "OK"]
    ready = len(failures) == 0

    return {
        "schema_version": SCHEMA_VERSION,
        "ready": ready,
        "host": {
            "os": platform.system(),
            "arch": platform.machine(),
            "is_wsl": is_wsl(),
            "python": platform.python_version(),
        },
        "summary": {
            "ok": len(oks),
            "info": len(infos),
            "fail": len(failures),
        },
        "blocking_checks": [c["id"] for c in failures],
        "next_command": "make check" if ready else None,
        "checks": checks,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Cross-platform prerequisite diagnostics for NTUST-Thesis-Template."
    )
    parser.add_argument("--json", action="store_true", help="Print structured JSON report to stdout.")
    parser.add_argument("--json-out", type=Path, help="Write structured JSON report to a file path.")
    parser.add_argument(
        "--deep",
        action="store_true",
        help="Run a linux/amd64 container smoke test when the pinned TeX Live image is already cached locally.",
    )
    args = parser.parse_args(argv)

    report = run_doctor(repo_root=REPO_ROOT, deep=args.deep)

    if args.json_out:
        out_path = args.json_out if args.json_out.is_absolute() else REPO_ROOT / args.json_out
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for c in report["checks"]:
            print(f"[{c['status']:4}] {c['id']}: {c['message']}")
            if c["status"] == "FAIL" and c.get("remediation"):
                print(f"       -> {c['remediation']}")
        if report["ready"]:
            print("\nDoctor passed. Ready to run 'make pdf' / 'make check'.")
        else:
            count = len(report["blocking_checks"])
            print(
                f"\nDoctor found {count} blocking issue(s): {', '.join(report['blocking_checks'])}."
            )

    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
