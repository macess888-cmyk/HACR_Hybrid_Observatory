import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "Receipts/HOSTILE_RUNTIME_CASE_001_RECEIPT.json"
SEAL = "Receipts/HOSTILE_RUNTIME_CASE_001_RECEIPT_SHA256.json"
VERIFIER = ROOT / "tools/receipt_integrity_verifier/verify_receipt.py"


def tracked_bytes(path):
    return subprocess.check_output(["git", "show", f":{path}"], cwd=ROOT)


def verify(path):
    return subprocess.run(
        [sys.executable, str(VERIFIER), str(path)],
        capture_output=True, text=True, timeout=10,
    )


class ReceiptTests(unittest.TestCase):
    def test_tracked_receipt_matches_seal(self):
        digest = hashlib.sha256(tracked_bytes(RECEIPT)).hexdigest()
        self.assertEqual(digest, json.loads(tracked_bytes(SEAL))["sha256"])

    def test_verifier_rejects_conflicting_classifications(self):
        original = tracked_bytes(RECEIPT)
        receipt = json.loads(original)
        self.assertEqual(receipt["semantic_output"], "SHADOW")

        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "receipt.json"
            fixture.write_bytes(original)
            baseline = verify(fixture)
            self.assertEqual(baseline.returncode, 0, baseline.stdout + baseline.stderr)
            self.assertIn("semantic_output: SHADOW", baseline.stdout)

            receipt["result"]["classification"] = "PASS"
            fixture.write_text(json.dumps(receipt), encoding="utf-8")
            conflict = verify(fixture)
            self.assertEqual(conflict.returncode, 1, conflict.stdout + conflict.stderr)
            self.assertIn(
                "FAIL: result.classification must match semantic_output",
                conflict.stdout,
            )


if __name__ == "__main__":
    unittest.main()
