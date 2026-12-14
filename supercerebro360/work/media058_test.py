"""Run from supercerebro360/work with python3 -B media058_test.py -v."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from media058 import office, diagnostic


class MediaChecks(unittest.TestCase):
    def test_two_versions(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/'office'
            args = root, 'Laboratorio', 'Prueba inicial', '=SUM(1,2)\nRevisión'
            report = office(*args)
            self.assertEqual(len(report['sha256']), 6)
            for file, digest in report['sha256'].items():
                self.assertEqual(hashlib.sha256((root/file).read_bytes()).hexdigest(),digest)
            with self.assertRaises(FileExistsError):
                office(*args)

    def test_reject_invalid(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/'bad'
            for bad in ('', 'x'*241, 'bad\x00', 'same'):
                with self.assertRaises(ValueError):
                    office(out, 'Lab','same', bad)
                self.assertFalse(out.exists())

    def test_media(self):
        with TemporaryDirectory() as temp:
            report = diagnostic(Path(temp)/'av')
            self.assertEqual(set(report['sha256']), {'clip.mp4','frame.png','tone.wav'})
            self.assertEqual(report['verified']['ocr'], 'LABTEST')
            print(report['verified'])


if __name__ == '__main__':
    unittest.main()
