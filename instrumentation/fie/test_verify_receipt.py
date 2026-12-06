import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


VERIFIER = Path(__file__).with_name("verify_receipt.py")


class ReceiptVerifierTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.receipt = self.root / "receipt.json"
        self.reference = self.root / "reference.json"

        self.receipt.write_bytes(b'{"case":"TEST_001"}')
        digest = hashlib.sha256(self.receipt.read_bytes()).hexdigest()

        self.reference.write_text(
            json.dumps({"sha256": digest}),
            encoding="utf-8"
        )

    def run_verifier(self, receipt=None, reference=None):
        return subprocess.run(
            [
                sys.executable,
                str(VERIFIER),
                str(receipt or self.receipt),
                str(reference or self.reference),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_matching_receipt(self):
        result = self.run_verifier()
        self.assertEqual(result.returncode, 0)
        self.assertIn("Status: PASS", result.stdout)

    def test_modified_receipt(self):
        self.receipt.write_bytes(b'{"case":"CHANGED"}')
        result = self.run_verifier()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Status: FAIL", result.stdout)

    def test_missing_receipt(self):
        self.receipt.unlink()
        result = self.run_verifier()
        self.assertEqual(result.returncode, 2)
        self.assertIn("Status: HOLD", result.stdout)

    def test_invalid_hash(self):
        self.reference.write_text(
            '{"sha256":"INVALID_HASH"}',
            encoding="utf-8"
        )
        result = self.run_verifier()
        self.assertEqual(result.returncode, 2)
        self.assertIn("Status: HOLD", result.stdout)

    def test_malformed_reference_json(self):
        self.reference.write_text(
            '{"sha256":',
            encoding="utf-8"
        )
        result = self.run_verifier()
        self.assertEqual(result.returncode, 2)
        self.assertIn("Status: HOLD", result.stdout)

    def test_non_object_reference_json(self):
        for value in (None, [], "reference", 42):
            with self.subTest(value=value):
                self.reference.write_text(json.dumps(value), encoding="utf-8")
                result = self.run_verifier()
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("Status: HOLD", result.stdout)

    def test_large_receipt_mutation(self):
        import hashlib

        original = b"A" * (70 * 1024)
        self.receipt.write_bytes(original)
        self.reference.write_text(
            json.dumps({"sha256": hashlib.sha256(original).hexdigest()}),
            encoding="utf-8",
        )

        result = self.run_verifier()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Status: PASS", result.stdout)

        with self.receipt.open("r+b") as receipt_file:
            receipt_file.seek(65_536)
            receipt_file.write(b"B")

        result = self.run_verifier()
        self.assertIn("Status: FAIL", result.stdout)

    def test_original_files_unchanged(self):
        before_receipt = self.receipt.read_bytes()
        before_reference = self.reference.read_bytes()

        self.run_verifier()

        self.assertEqual(self.receipt.read_bytes(), before_receipt)
        self.assertEqual(self.reference.read_bytes(), before_reference)


if __name__ == "__main__":
    unittest.main()
