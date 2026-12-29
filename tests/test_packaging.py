import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from scripts.package_preview import verify


class PackageTests(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            for name, digest, valid in (
                ("readme", hashlib.sha256(b"x").hexdigest(), True),
                ("readme", "wrong", False),
                (".private/example", hashlib.sha256(b"x").hexdigest(), False),
            ):
                path = Path(d) / "preview.zip"
                with ZipFile(path, "w") as archive:
                    archive.writestr(name, b"x")
                    archive.writestr("manifest.json", json.dumps({"files": {name: digest}}))
                if valid:
                    self.assertEqual(verify(path), 2)
                else:
                    with self.assertRaises(ValueError):
                        verify(path)
