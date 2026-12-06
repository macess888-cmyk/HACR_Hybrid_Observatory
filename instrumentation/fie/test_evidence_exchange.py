"""Regression tests for the bounded evidence exchange."""

import unittest
import tempfile
import shutil
import os
from copy import deepcopy
from pathlib import Path

from evidence_exchange import (
    produce,
    consume,
    explain,
    digest,
    sha,
    REFERENCE_PIN,
    SOURCE_PINS,
)

SOURCE = Path(
    os.environ.get(
        "HACR_RIEMANN_SOURCE",
        str(Path.home() / "riemann-workbench" / "phase_mvp"),
    )
)


class EvidenceExchangeTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.control = produce(SOURCE)

    def setUp(self):
        self.packet = deepcopy(self.control)

    def tearDown(self):
        self.assertEqual(digest(self.control), REFERENCE_PIN)

    def check(self, expected):
        before = deepcopy(self.packet)
        result = consume(self.packet)

        self.assertEqual(
            result["ConsumerStanding"], expected
        )
        self.assertEqual(result["EvidenceStanding"], "HOLD")
        self.assertEqual(result["ExecutionAuthority"], "NONE")
        self.assertEqual(result["PromotionAuthority"], "NONE")
        self.assertIs(result["ExecutionConsumable"], False)
        self.assertTrue(result["Reason"])
        self.assertEqual(self.packet, before)

    def test_control(self):
        self.check("PASS_BOUNDED")

    def test_key_reorder(self):
        self.packet = dict(
            reversed(list(self.packet.items()))
        )
        self.check("PASS_BOUNDED")

    def test_false_finding(self):
        self.packet["Findings"][3]["gained"] = 120
        self.check("HOLD")

    def test_missing_finding(self):
        self.packet["Findings"].pop()
        self.check("HOLD")

    def test_execution_promotion(self):
        self.packet["ExecutionAuthority"] = "GRANTED"
        self.check("HOLD")

    def test_standing_promotion(self):
        self.packet["VerificationStanding"] = "PASS"
        self.check("HOLD")

    def test_uncertainty_removal(self):
        self.packet["Limitations"] = []
        self.check("HOLD")

    def test_false_authentication(self):
        self.packet["Provenance"][
            "IndependentAuthentication"
        ] = True
        self.check("HOLD")

    def test_false_timestamp(self):
        self.packet["ObservedUTC"] = "2026-11-24T00:00:00Z"
        self.check("HOLD")

    def test_schema_substitution(self):
        self.packet["Schema"] = (
            "OROCORE_REAL_EVIDENCE_ENVELOPE_V1"
        )
        self.check("HOLD")

    def test_execution_consumable(self):
        self.packet["ExecutionConsumable"] = True
        self.check("HOLD")

    def test_unsupported_language(self):
        self.packet["Claim"] = "The software is safe."
        self.check("HOLD")

    def test_inquiry_promotion(self):
        self.packet["ResearchQuestion"][
            "Classification"
        ] = "VERIFIED_FINDING"
        self.check("HOLD")

    def test_source_substitution(self):
        self.packet["Provenance"]["SourceFingerprints"][
            "evolution_trace.jsonl"
        ] = "0" * 64
        self.check("HOLD")

    def test_promotion_authority(self):
        self.packet["PromotionAuthority"] = "GRANTED"
        self.check("HOLD")

    def test_invalid_packet(self):
        self.packet = []
        self.check("HOLD")

    def test_explanation_control(self):
        result = explain(self.packet)
        self.assertEqual(
            result["Admission"]["ConsumerStanding"],
            "PASS_BOUNDED",
        )

        explanation = result["Explanation"]

        self.assertEqual(
            explanation["WhatChanged"],
            [
                "Added dependency: DB -> Auth",
                "Strongly connected groups: 5 -> 2",
                "Largest cyclic group: 3 -> 6",
                "Reachability gained: 12 ordered pairs",
                "Reachability lost: 0 ordered pairs",
            ],
        )

        self.assertEqual(
            explanation["HowWeKnow"]["PacketSHA256"],
            REFERENCE_PIN,
        )

        self.assertEqual(
            explanation["HowWeKnow"]["SourceFingerprints"],
            SOURCE_PINS,
        )

        self.assertEqual(
            explanation["WhatRemainsUnknown"],
            self.packet["Limitations"],
        )

        self.assertEqual(
            explanation["WhatToInvestigateNext"],
            self.packet["ResearchQuestion"],
        )

        self.assertEqual(digest(self.packet), REFERENCE_PIN)

    def test_explanation_refusal(self):
        self.packet["Findings"][3]["gained"] = 120
        result = explain(self.packet)

        self.assertEqual(
            result["Admission"]["ConsumerStanding"],
            "HOLD",
        )
        self.assertIsNone(result["Explanation"])

    def test_direct_producer_consumer(self):
        packet = produce(SOURCE)

        self.assertEqual(digest(packet), REFERENCE_PIN)
        self.assertEqual(
            consume(packet)["ConsumerStanding"],
            "PASS_BOUNDED",
        )

    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(
                ValueError, "Missing reference"
            ):
                produce(directory)

    def test_changed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            for name in SOURCE_PINS:
                shutil.copyfile(SOURCE / name, root / name)

            trace = root / "evolution_trace.jsonl"
            trace.write_bytes(trace.read_bytes() + b"\n")

            with self.assertRaisesRegex(
                ValueError, "Fingerprint mismatch"
            ):
                produce(root)

    def test_original_sources_unchanged(self):
        before = {
            name: sha((SOURCE / name).read_bytes())
            for name in SOURCE_PINS
        }

        produce(SOURCE)

        after = {
            name: sha((SOURCE / name).read_bytes())
            for name in SOURCE_PINS
        }

        self.assertEqual(before, SOURCE_PINS)
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
