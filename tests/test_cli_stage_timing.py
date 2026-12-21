"""The CLI prints the time of each OCR stage to stderr (issue #74)."""

import contextlib
import io
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import markitdown_cli
from document_core import find_tesseract
from tests.test_ocr_shared_resources import make_shared_resources_pdf

STAGE_LINE = r"^\s+{name}: \d+\.\d s$"


class CliStageTimingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="markitdowntool_cli74_"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        if not find_tesseract(Path(markitdown_cli.__file__).resolve().parent):
            self.skipTest("needs Tesseract")
        # The managed tessdata folder on a source checkout holds no Tesseract configs; use the system data.
        patcher = mock.patch("language_manager.prepare_managed_language_data", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.source = make_shared_resources_pdf(self.root / "shared.pdf")

    def run_cli(self, *extra):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            code = markitdown_cli.main(
                ["convert", str(self.source), "-o", str(self.root / "out"), "--force-ocr", *extra]
            )
        return code, stderr.getvalue()

    def test_each_stage_is_printed_with_its_time(self):
        code, err = self.run_cli()
        self.assertEqual(code, 0, err)
        for name in ("OCR pages", "OCR post-processing", "Markdown"):
            self.assertRegex(err, re.compile(STAGE_LINE.format(name=re.escape(name)), re.M))

    def test_quiet_prints_no_stage_lines(self):
        code, err = self.run_cli("--quiet")
        self.assertEqual(code, 0, err)
        self.assertNotIn(" s\n", err)


if __name__ == "__main__":
    unittest.main()
