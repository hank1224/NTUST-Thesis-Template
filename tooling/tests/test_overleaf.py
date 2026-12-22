"""Unit tests for tooling.overleaf."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tooling import doctor, overleaf


FAKE_TTF = b"\x00\x01\x00\x00" + b"\x00" * 32


def build_fake_thesis_repo(
    root: Path,
    with_fonts: bool = True,
    with_signed_form: bool = False,
    configure_form_in_metadata: bool = False,
) -> None:
    (root / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (root / "README.md").write_text("# Private repo readme\n", encoding="utf-8")
    (root / "tooling").mkdir(parents=True)
    (root / "tooling" / "secret.py").write_text("x = 1\n", encoding="utf-8")

    (root / "thesis" / "config").mkdir(parents=True)
    rec_val = "thesis/assets/forms/advisor.pdf" if configure_form_in_metadata else ""
    (root / "thesis" / "config" / "metadata.tex").write_text(
        f"\\NTUSTRecommendationFile{{{rec_val}}}\n\\NTUSTApprovalFile{{}}\n",
        encoding="utf-8",
    )

    forms_dir = root / "thesis" / "assets" / "forms"
    forms_dir.mkdir(parents=True)
    (forms_dir / "README.md").write_text("# Forms\n", encoding="utf-8")
    if with_signed_form:
        (forms_dir / "advisor.pdf").write_bytes(b"%PDF-1.4 fake signed form")

    if with_fonts:
        for rel in doctor.REQUIRED_FONTS:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(FAKE_TTF)


class OverleafTests(unittest.TestCase):
    def test_fails_closed_when_fonts_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_thesis_repo(root, with_fonts=False)
            code, payload = overleaf.build_overleaf_zip(repo_root=root)
            self.assertEqual(code, 1)
            self.assertFalse(payload["ok"])
            self.assertFalse((root / "build" / "overleaf-upload.zip").exists())

    def test_packages_root_level_zip_excluding_private_forms_and_repo_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_thesis_repo(
                root,
                with_fonts=True,
                with_signed_form=True,
                configure_form_in_metadata=True,
            )
            code, payload = overleaf.build_overleaf_zip(repo_root=root)
            self.assertEqual(code, 0)
            self.assertTrue(payload["ok"])
            self.assertEqual(len(payload["warnings"]), 1)
            self.assertIn("advisor.pdf", payload["warnings"][0])

            zip_path = root / "build" / "overleaf-upload.zip"
            self.assertTrue(zip_path.is_file())
            with zipfile.ZipFile(zip_path) as zf:
                names = set(zf.namelist())

            self.assertIn("main.tex", names)
            self.assertIn("thesis/assets/forms/README.md", names)
            self.assertIn("thesis/assets/fonts/cjk/kaiu.ttf", names)
            self.assertNotIn("thesis/assets/forms/advisor.pdf", names)
            self.assertNotIn("README.md", names)
            self.assertNotIn("tooling/secret.py", names)
            self.assertNotIn("latexmkrc", names)

    def test_include_forms_flag_includes_signed_forms_without_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_thesis_repo(
                root,
                with_fonts=True,
                with_signed_form=True,
                configure_form_in_metadata=True,
            )
            code, payload = overleaf.build_overleaf_zip(repo_root=root, include_forms=True)
            self.assertEqual(code, 0)
            self.assertEqual(payload["warnings"], [])
            with zipfile.ZipFile(root / "build" / "overleaf-upload.zip") as zf:
                self.assertIn("thesis/assets/forms/advisor.pdf", set(zf.namelist()))

    def test_enforces_overleaf_file_count_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_thesis_repo(root, with_fonts=True)
            with mock.patch.object(overleaf, "OVERLEAF_MAX_UPLOAD_FILES", 3):
                code, payload = overleaf.build_overleaf_zip(repo_root=root)
            self.assertEqual(code, 1)
            self.assertFalse(payload["ok"])
            self.assertTrue(any("upload limit" in err for err in payload["errors"]))

    def test_enforces_overleaf_per_file_size_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_fake_thesis_repo(root, with_fonts=True)
            with mock.patch.object(overleaf, "OVERLEAF_MAX_FILE_BYTES", 10):
                code, payload = overleaf.build_overleaf_zip(repo_root=root)
            self.assertEqual(code, 1)
            self.assertFalse(payload["ok"])
            self.assertTrue(any("50 MB" in err for err in payload["errors"]))


if __name__ == "__main__":
    unittest.main()
