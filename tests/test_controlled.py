"""Checks of the fixed host tool. No service or inference needed."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.controlled_demo import apply_call, exercise, run_checks, SOURCES


GOOD = '{"tool":"set_operation","operation":"add"}'


class ControlledTests(unittest.TestCase):
    def test_baseline_and_fixed_repair(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "total.py"
            source.write_bytes(SOURCES["subtract"])
            self.assertFalse(run_checks(source))
            self.assertEqual(apply_call(root, GOOD), "passed")
            self.assertEqual(source.read_bytes(), SOURCES["add"])
            self.assertEqual(list(root.iterdir()), [source])

    def test_invalid_model_output_does_not_modify_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "total.py"
            source.write_bytes(SOURCES["subtract"])
            for malformed in (
                "[]", "{}", "null", "malformed", GOOD + "extra",
                GOOD.replace("add", "source code"), GOOD.replace("set_operation", "write_file"),
                GOOD[:-1] + ',"path":"elsewhere"}', GOOD[:-1] + ',"operation":"add"}',
                GOOD.replace('"add"', '["add"]'),
            ):
                with self.subTest(text=malformed), self.assertRaises(ValueError):
                    apply_call(root, malformed)
                self.assertEqual(source.read_bytes(), SOURCES["subtract"])

    def test_untrusted_file_is_never_executed_or_replaced(self):
        with TemporaryDirectory() as tmp, patch("scripts.controlled_demo.subprocess.run") as run:
            root = Path(tmp)
            source = root / "total.py"
            source.write_bytes(b"untrusted")
            with self.assertRaises(ValueError):
                run_checks(source)
            with self.assertRaises(ValueError):
                apply_call(root, GOOD)
            self.assertEqual(source.read_bytes(), b"untrusted")
            run.assert_not_called()

    def test_mismatched_report_is_recorded(self):
        responses = [{"status": "succeeded", "result": value} for value in
                     (GOOD, '{"status":"failed"}')]
        with TemporaryDirectory() as tmp, patch("scripts.controlled_demo.ask", side_effect=responses):
            result = exercise(Path(tmp), None)
            self.assertEqual(result["tests"], "passed")
            self.assertFalse(result["report_matches"])

    def test_valid_operation_can_still_fail(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "total.py").write_bytes(SOURCES["subtract"])
            self.assertEqual(apply_call(root, GOOD.replace("add", "multiply")), "failed")
