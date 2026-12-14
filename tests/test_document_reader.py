import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from kasa_sr.vision_comm.document_files import read_typed_file
from kasa_sr.vision_comm.handwriting import handwriting_rows


class TestDocumentReader(unittest.TestCase):
    def test_word_paragraph_and_table_cell_order(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "lesson.docx"
            with ZipFile(source, "w") as doc:
                doc.writestr("word/document.xml", '''
                <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                  <w:body><w:p><w:r><w:t>Heading</w:t></w:r></w:p><w:p/>
                    <w:tbl><w:tr>
                      <w:tc><w:p><w:r><w:t>First</w:t></w:r></w:p></w:tc>
                      <w:tc><w:p/></w:tc>
                      <w:tc><w:p><w:r><w:t>Last</w:t></w:r></w:p></w:tc>
                    </w:tr></w:tbl>
                  </w:body>
                </w:document>''')
            self.assertEqual(read_typed_file(source), ["Heading", "", "First, blank, Last"])

    def test_read_utf16_text_and_reject_invalid_word(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "lesson.txt"
            source.write_text("one\n\nthree", encoding="utf-16")
            self.assertEqual(read_typed_file(source), ["one", "", "three"])
            invalid = source.with_suffix(".docx")
            invalid.write_bytes(b"not a Word archive")
            with self.assertRaises(ValueError):
                read_typed_file(invalid)

    def test_groups_ink_bands_and_ignores_single_pixel_noise(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy is supplied by the document runtime")
        mask = np.zeros((100, 180), dtype=np.uint8)
        mask[7, 50] = 255
        mask[20:30, 20:140] = 255
        mask[55:69, 30:150] = 255
        self.assertEqual(list(handwriting_rows(mask)), [(20, 30), (55, 69)])

    def test_wide_handwritten_line_is_not_discarded_as_a_page_block(self):
        from importlib.util import find_spec

        if find_spec("cv2") is None:
            self.skipTest("OpenCV is supplied by the document runtime")
        import numpy as np
        from kasa_sr.vision_comm.handwriting import line_images
        crop = np.full((120, 1800, 3), 255, dtype=np.uint8)
        crop[28:90, 65:-65:12] = 0
        self.assertEqual(len(list(line_images(crop))), 1)
        self.assertEqual(list(line_images(np.full_like(crop, 255))), [])

    def test_handwriting_turns_off_runtime_telemetry_before_opening_models(self):
        from unittest.mock import Mock, call, patch
        from kasa_sr.vision_comm.handwriting import HandwritingReader

        ort = Mock()
        tokenizer = Mock()
        with patch.dict("sys.modules", onnxruntime=ort, tokenizers=tokenizer):
            HandwritingReader(Path("model"))
        self.assertEqual(ort.method_calls[0], call.disable_telemetry_events())

    def test_document_powershell_helpers_parse_on_windows(self):
        import base64
        import subprocess
        import sys
        from kasa_sr.vision_comm.pdf_ocr import PDF_SCRIPT
        from kasa_sr.vision_comm.windows_ocr import OCR_SCRIPT
        if sys.platform != "win32":
            self.skipTest("Windows PowerShell parser required")
        parser = (
            "$src=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine())); "
            "$t=$null; $e=$null; [System.Management.Automation.Language.Parser]::ParseInput($src,[ref]$t,[ref]$e) "
            "| Out-Null; if ($e.Count) { $e | Out-String | Write-Error; exit 1 }"
        )
        for script in (PDF_SCRIPT, OCR_SCRIPT):
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", parser],
                                    input=base64.b64encode(script.encode()) + b"\n",
                                    capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
