"""Regression for issue #72: OCR post-processing hung on PDFs whose form XObjects share one /Resources."""

import shutil
import tempfile
import time
import unittest
from pathlib import Path

from document_core import find_tesseract, run_ocr

FORMS = 5
PAGES = 20
# OCRmyPDF 17.13 needed FORMS ** 10 visits per page here (hours for a real file); a fixed build takes seconds.
CEILING_SECONDS = 90


def make_shared_resources_pdf(path: Path) -> Path:
    import pikepdf

    pdf = pikepdf.new()
    shared = pikepdf.Dictionary()
    forms = []
    for index in range(FORMS):
        form = pdf.make_stream(b"0.8 g 10 10 50 50 re f")
        form.Type = pikepdf.Name.XObject
        form.Subtype = pikepdf.Name.Form
        form.BBox = [0, 0, 100, 100]
        forms.append(form)
    xobjects = pikepdf.Dictionary({f"/Fm{i}": form for i, form in enumerate(forms)})
    shared.XObject = xobjects
    for form in forms:
        form.Resources = shared
    for number in range(PAGES):
        content = pdf.make_stream(f"/Fm{number % FORMS} Do".encode())
        pdf.add_blank_page(page_size=(200, 200))
        page = pdf.pages[-1]
        page.Contents = content
        page.Resources = shared
    pdf.save(path)
    return path


class SharedResourcesOcrTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="markitdowntool_ocr72_"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.project_dir = Path(__file__).resolve().parent.parent
        if not find_tesseract(self.project_dir):
            self.skipTest("needs Tesseract")

    def test_pdf_with_self_referencing_form_resources_finishes_quickly(self):
        source = make_shared_resources_pdf(self.root / "shared.pdf")
        output_dir = self.root / "out"
        output_dir.mkdir()

        started = time.monotonic()
        result = run_ocr(source, ["eng"], output_dir, self.project_dir)
        elapsed = time.monotonic() - started

        self.assertTrue(result.exists())
        self.assertLess(elapsed, CEILING_SECONDS)

    def test_post_processing_stages_are_logged(self):
        source = make_shared_resources_pdf(self.root / "shared.pdf")
        output_dir = self.root / "out"
        output_dir.mkdir()

        with self.assertLogs("document_core", level="INFO") as logs:
            run_ocr(source, ["eng"], output_dir, self.project_dir)

        text = "\n".join(logs.output)
        self.assertIn("OCR post-processing started", text)
        self.assertIn("OCR post-processing finished", text)


if __name__ == "__main__":
    unittest.main()
