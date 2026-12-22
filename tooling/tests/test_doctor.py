"""Unit tests for tooling.doctor."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tooling import doctor


FAKE_TTF = b"\x00\x01\x00\x00" + b"\x00" * 32


def build_fake_repo(root: Path, with_fonts: bool = True, crlf_script: bool = False) -> None:
    (root / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (root / "thesis" / "assets" / "fonts" / "times").mkdir(parents=True)
    (root / "thesis" / "assets" / "fonts" / "cjk").mkdir(parents=True)
    (root / "tooling" / "latex").mkdir(parents=True)

    eol = b"\r\n" if crlf_script else b"\n"
    (root / "tooling" / "latex" / "run-in-docker.sh").write_bytes(b"#!/usr/bin/env bash" + eol)
    (root / "tooling" / "latex" / "build-in-container.sh").write_bytes(b"#!/usr/bin/env bash" + eol)
    (root / "tooling" / "latex" / "texlive-image.lock").write_bytes(
        b'THESIS_TEXLIVE_IMAGE="ghcr.io/example/tl@sha256:abc123"'
        + eol
        + b'THESIS_TEXLIVE_PLATFORM="linux/amd64"'
        + eol
    )

    if with_fonts:
        for rel in doctor.REQUIRED_FONTS:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(FAKE_TTF)


class DoctorTests(unittest.TestCase):
    def test_all_checks_pass_with_valid_repo_and_docker_x86(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_repo(root, with_fonts=True)

            def fake_cmd(cmd, timeout=8, limit=4000):
                if "info" in cmd:
                    return {"returncode": 0, "stdout": "29.10.2|linux|x86_64\n", "stderr": "", "timed_out": False}
                if "inspect" in cmd:
                    return {"returncode": 0, "stdout": "[]", "stderr": "", "timed_out": False}
                return {"returncode": 0, "stdout": "", "stderr": "", "timed_out": False}

            with mock.patch.object(doctor.shutil, "which", return_value="/usr/local/bin/docker"), \
                 mock.patch.object(doctor, "bounded_command", side_effect=fake_cmd):
                report = doctor.run_doctor(repo_root=root, deep=False)

            self.assertTrue(report["ready"])
            self.assertEqual(report["blocking_checks"], [])
            self.assertEqual(report["next_command"], "make check")
            checks = {c["id"]: c for c in report["checks"]}
            self.assertEqual(checks["docker_platform"]["details"]["mode"], "native")
            self.assertEqual(checks["texlive_image_cache"]["status"], "OK")

    def test_arm64_emulated_platform_and_uncached_image_still_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_repo(root, with_fonts=True)

            def fake_cmd(cmd, timeout=8, limit=4000):
                if "info" in cmd:
                    return {"returncode": 0, "stdout": "29.10.2|linux|aarch64\n", "stderr": "", "timed_out": False}
                return {"returncode": 1, "stdout": "", "stderr": "No such image", "timed_out": False}

            with mock.patch.object(doctor.shutil, "which", return_value="/usr/local/bin/docker"), \
                 mock.patch.object(doctor, "bounded_command", side_effect=fake_cmd):
                report = doctor.run_doctor(repo_root=root, deep=False)

            self.assertTrue(report["ready"])
            checks = {c["id"]: c for c in report["checks"]}
            self.assertEqual(checks["docker_platform"]["details"]["mode"], "emulated")
            self.assertEqual(checks["texlive_image_cache"]["status"], "INFO")

    def test_detects_crlf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_repo(root, with_fonts=True, crlf_script=True)
            res = doctor.check_line_endings(root)
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("tooling/latex/run-in-docker.sh", res["details"]["crlf_files"])

    def test_detects_font_case_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_repo(root, with_fonts=False)
            for rel in doctor.REQUIRED_FONTS:
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                if p.name == "kaiu.ttf":
                    (p.parent / "KAIU.TTF").write_bytes(FAKE_TTF)
                else:
                    p.write_bytes(FAKE_TTF)

            res = doctor.check_fonts(root)
            self.assertEqual(res["status"], "FAIL")
            self.assertEqual(
                res["details"]["case_mismatches"].get("thesis/assets/fonts/cjk/kaiu.ttf"),
                "KAIU.TTF",
            )

    def test_detects_corrupt_font_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_repo(root, with_fonts=True)
            (root / "thesis/assets/fonts/cjk/kaiu.ttf").write_bytes(b"<html>not a font</html>")
            res = doctor.check_fonts(root)
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("thesis/assets/fonts/cjk/kaiu.ttf", res["details"]["invalid_header"])

    def test_detects_docker_windows_containers_mode(self) -> None:
        def fake_cmd(cmd, timeout=8, limit=4000):
            return {"returncode": 0, "stdout": "29.10.2|windows|x86_64\n", "stderr": "", "timed_out": False}

        with mock.patch.object(doctor.shutil, "which", return_value="C:\\Program Files\\Docker\\docker.exe"), \
             mock.patch.object(doctor, "bounded_command", side_effect=fake_cmd):
            res = doctor.check_docker(image="img@sha256:123", target_platform="linux/amd64", deep=False)

        by_id = {c["id"]: c for c in res}
        self.assertEqual(by_id["docker_daemon"]["status"], "FAIL")
        self.assertIn("Linux containers", by_id["docker_daemon"]["remediation"])

    def test_detects_linux_docker_permission_denied(self) -> None:
        def fake_cmd(cmd, timeout=8, limit=4000):
            return {
                "returncode": 1,
                "stdout": "",
                "stderr": "permission denied while trying to connect to the Docker daemon socket",
                "timed_out": False,
            }

        with mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/docker"), \
             mock.patch.object(doctor, "bounded_command", side_effect=fake_cmd):
            res = doctor.check_docker(image="img@sha256:123", target_platform="linux/amd64", deep=False)

        by_id = {c["id"]: c for c in res}
        self.assertEqual(by_id["docker_daemon"]["status"], "FAIL")
        self.assertIn("docker", by_id["docker_daemon"]["remediation"])


if __name__ == "__main__":
    unittest.main()
