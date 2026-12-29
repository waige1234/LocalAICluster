import unittest
from scripts.check_public import unsafe


class Privacy(unittest.TestCase):
    def test_private_files(self):
        for name in ['.private/report.md', 'data/test', 'x/model.gguf', 'key.jks', 'test.log']:
            self.assertTrue(unsafe(name, b'x'))

    def test_content(self):
        for data in (b'ghp_' + b'z' * 32, b'192.' + b'168.1.2', bytes(2)):
            self.assertTrue(unsafe('docs/readme.md', data))
        self.assertFalse(unsafe('docs/readme.md', b'Synthetic example'))
