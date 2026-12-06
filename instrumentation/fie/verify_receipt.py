import argparse
import hashlib
import json
from pathlib import Path


def verify(receipt_path, reference_path):
    receipt = Path(receipt_path)
    reference = Path(reference_path)

    if not receipt.is_file() or not reference.is_file():
        return "HOLD", "Required file missing"

    try:
        metadata = json.loads(reference.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            return "HOLD", "Expected a JSON object in the reference"

        expected = metadata.get("sha256")

        if not isinstance(expected, str):
            return "HOLD", "Missing expected SHA-256"

        if len(expected) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in expected
        ):
            return "HOLD", "Invalid SHA-256 format"

        receipt_hash = hashlib.sha256()
        with receipt.open("rb") as receipt_file:
            for chunk in iter(lambda: receipt_file.read(65536), b""):
                receipt_hash.update(chunk)
        actual = receipt_hash.hexdigest()

        if actual.lower() != expected.lower():
            return "FAIL", "Receipt hash mismatch"

        return "PASS", "Receipt matches recorded SHA-256"

    except (OSError, ValueError, TypeError) as error:
        return "HOLD", f"Inspection error: {error}"


def main():
    parser = argparse.ArgumentParser(
        description="HACR read-only evidence integrity verifier"
    )
    parser.add_argument("receipt")
    parser.add_argument("reference")
    args = parser.parse_args()

    status, reason = verify(args.receipt, args.reference)

    print(f"Status: {status}")
    print(f"Reason: {reason}")
    print("Reference trust: NOT INDEPENDENTLY ESTABLISHED")
    print("Authority: NONE")
    print("Execution effects: NONE")
    print("HASH MATCH != TRUTH")

    return {"PASS": 0, "FAIL": 1, "HOLD": 2}[status]


if __name__ == "__main__":
    raise SystemExit(main())
