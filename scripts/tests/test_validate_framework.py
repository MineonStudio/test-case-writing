#!/usr/bin/env python3
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_framework.py"


class FrameworkValidatorTests(unittest.TestCase):
    def test_framework_ok(self):
        proc = subprocess.run([sys.executable, str(SCRIPT), "--json"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"]["categories"], 34)
        self.assertEqual(report["counts"]["topics"], 184)
        self.assertEqual(report["counts"]["checkpoints"], 659)

    def test_duplicate_key_detection(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import validate_framework as vf

        with self.assertRaises(vf.DuplicateKeyError):
            json.loads('{"a": 1, "a": 2}', object_pairs_hook=vf.no_duplicate_pairs)


if __name__ == "__main__":
    unittest.main()
