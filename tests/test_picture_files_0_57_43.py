"""Never guess an Explorer selection or reuse another conversion's picture."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
import zlib

from kasa_sr.vision_comm.picture_files import picture_png, rtf_document, selected_explorer_file


def png(width, height, color=0):
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
    raw = (b'\0' + bytes([color]) * width) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def collection(items):
    return NS(Count=len(items), Item=lambda i: items[i])


def window(hwnd, selected=(), focused=None):
    doc = NS(SelectedItems=lambda: collection([NS(Path=p) for p in selected]),
             FocusedItem=NS(Path=focused) if focused else None)
    return NS(HWND=hwnd, Document=doc)


def shell_selection(windows, hwnd=42):
    comtypes = ModuleType('comtypes')
    client = ModuleType('comtypes.client')
    client.CreateObject = Mock(return_value=NS(Windows=lambda: collection(windows)))
    comtypes.client = client
    with patch.dict(sys.modules, {'comtypes': comtypes, 'comtypes.client': client}):
        return selected_explorer_file(hwnd)


class ExplorerSelectionTests(unittest.TestCase):
    def test_exact_single_selection_only_in_requested_window(self):
        self.assertEqual(shell_selection([window(9, [r'C:\other.png']),
                                          window(42, [r'C:\chosen.png'], r'c:\CHOSEN.png')]),
                         r'C:\chosen.png')

    def test_multiple_selection_is_not_an_instruction_to_read_first_file(self):
        self.assertIsNone(shell_selection([window(42, [r'C:\first.png', r'C:\second.png'], r'C:\second.png')]))

    def test_focus_without_selection_does_not_authorize_a_picture(self):
        self.assertIsNone(shell_selection([window(42, [], r'C:\last-focus.png')]))

    def test_different_selected_and_focused_files_are_ambiguous(self):
        self.assertIsNone(shell_selection([window(42, [r'C:\selected.png'], r'C:\focused.png')]))

    def test_two_views_sharing_window_handle_do_not_choose_hidden_tab(self):
        self.assertIsNone(shell_selection([window(42, [r'C:\hidden.png']), window(42, [r'C:\visible.png'])]))

    def test_missing_window_and_empty_handle_return_no_selection(self):
        self.assertIsNone(shell_selection([window(7, [r'C:\other.png'])]))
        self.assertIsNone(shell_selection([window(0, [r'C:\unknown.png'])], hwnd=0))


class PictureConversionTests(unittest.TestCase):
    def test_valid_small_png_does_not_launch_decoder(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'valid.png'
            src.write_bytes(png(20, 10))
            with patch('subprocess.run') as run:
                self.assertEqual(picture_png(str(src)), src.read_bytes())
                run.assert_not_called()

    def test_small_compressed_but_large_dimension_png_uses_decoder(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'large.png'
            src.write_bytes(png(2000, 1))
            scaled = png(1600, 1)
            def convert(*args, **kwargs):
                Path(kwargs['env']['KASA_OUT']).write_bytes(scaled)
                return NS(returncode=0)
            with patch('subprocess.run', side_effect=convert) as run:
                self.assertEqual(picture_png(str(src), 1600), scaled)
                run.assert_called_once()

    def test_failed_decoder_cannot_return_even_a_valid_leftover_image(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'source.jpg'
            src.write_bytes(b'not a jpg')
            def convert(*args, **kwargs):
                Path(kwargs['env']['KASA_OUT']).write_bytes(png(20, 20, 8))
                if kwargs.get('check'):
                    raise subprocess.CalledProcessError(1, args[0])
                return NS(returncode=1)
            with patch('subprocess.run', side_effect=convert):
                self.assertIsNone(picture_png(str(src)))

    def test_each_conversion_has_its_own_output_and_cleans_it_up(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'source.jpg'
            src.write_bytes(b'placeholder')
            outputs = []
            def convert(*args, **kwargs):
                path = Path(kwargs['env']['KASA_OUT'])
                outputs.append(path)
                path.write_bytes(png(20, 20, len(outputs)))
                return NS(returncode=0)
            with patch('subprocess.run', side_effect=convert):
                self.assertEqual(picture_png(str(src)), png(20, 20, 1))
                self.assertEqual(picture_png(str(src)), png(20, 20, 2))
            self.assertNotEqual(outputs[0], outputs[1])
            self.assertTrue(all(not p.exists() for p in outputs))

    def test_failed_missing_or_malformed_png_is_not_returned_as_picture(self):
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / 'missing.png'
            malformed = Path(td) / 'fake.png'
            malformed.write_bytes(b'not an image')
            with patch('subprocess.run', side_effect=OSError('decoder unavailable')):
                self.assertIsNone(picture_png(str(missing)))
                self.assertIsNone(picture_png(str(malformed)))

    def test_decoder_result_must_have_valid_bounded_dimensions(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'source.jpg'
            src.write_bytes(b'placeholder')
            def convert(*args, **kwargs):
                Path(kwargs['env']['KASA_OUT']).write_bytes(png(2000, 1))
                return NS(returncode=0)
            with patch('subprocess.run', side_effect=convert):
                self.assertIsNone(picture_png(str(src), 1600))

    def test_ocr_export_handles_supplementary_unicode_as_surrogate_pairs(self):
        rtf = rtf_document('Photo', ['A 😀 and é'])
        self.assertIn(r'\u-10179?\u-8704?', rtf)
        self.assertIn(r'\u233?', rtf)
        rtf.encode('ascii')


if __name__ == '__main__':
    unittest.main()
