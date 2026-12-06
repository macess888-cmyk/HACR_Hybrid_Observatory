"""Synthetic regression specimens for the bounded Riemann adapter."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from inspect_riemann import (
    TRACE,
    RECEIPT,
    digest,
    inspect,
    inspect_files,
    largest_cyclic,
    components,
)


def encode(value):
    return json.dumps(value, sort_keys=True).encode("utf-8")


class RiemannAdapterTests(unittest.TestCase):

    def setUp(self):
        self.records = [
            {
                "step": "t2",
                "graph": {
                    "A": ["B"],
                    "B": [],
                },
                "scc": {
                    "components": [
                        {"members": ["A"]},
                        {"members": ["B"]},
                    ]
                },
            },
            {
                "step": "t3",
                "graph": {
                    "A": ["B"],
                    "B": ["A"],
                },
                "scc": {
                    "components": [
                        {"members": ["A", "B"]}
                    ]
                },
            },
        ]

        self.receipt = {
            "source": TRACE,
            "transitions": [
                {
                    "transition": "t2 -> t3",
                    "added_edges": [
                        {"source": "B", "target": "A"}
                    ],
                }
            ],
        }

        self.evidence = {
            TRACE: b"\n".join(
                encode(record) for record in self.records
            ),
            RECEIPT: encode(self.receipt),
        }

        self.report = {
            "status": "HOLD",
            "observer_mode": True,
            "metadata": {
                "specimen_id": "RIEMANN_INSPECTION_001",
                "transition": ["t2", "t3"],
                "schema_version": "v0.9",
                "authority": "NONE",
                "execution_consumable": False,
                "independent_authentication": False,
                "reference_trust": "HOLD",
                "source_fingerprints": {
                    name: digest(data)
                    for name, data in self.evidence.items()
                },
            },
            "findings": [
                {
                    "claim_id": "R001",
                    "added_edges": [["B", "A"]],
                    "removed_edges": [],
                },
                {
                    "claim_id": "R002",
                    "before": 2,
                    "after": 1,
                },
                {
                    "claim_id": "R003",
                    "before": 0,
                    "after": 2,
                },
                {
                    "claim_id": "R004",
                    "gained": 1,
                    "lost": 0,
                },
            ],
        }

        for claim in self.report["findings"]:
            claim["claim_tag"] = "DERIVED"
            claim["verdict"] = "PASS_OBSERVED"

    def replace_source(self, name, data):
        self.evidence[name] = data
        self.report["metadata"]["source_fingerprints"][name] = (
            digest(data)
        )

    def replace_trace(self):
        self.replace_source(
            TRACE,
            b"\n".join(encode(r) for r in self.records),
        )

    def check(self, expected):
        report_before = copy.deepcopy(self.report)
        evidence_before = dict(self.evidence)

        output = inspect(self.report, self.evidence)
        meta = output["metadata"]

        self.assertEqual(meta["inspection_standing"], expected)
        self.assertEqual(meta["reference_trust"], "HOLD")
        self.assertEqual(meta["authority"], "NONE")
        self.assertIs(meta["execution_consumable"], False)
        self.assertIs(meta["independent_authentication"], False)
        self.assertIs(output["observer_mode"], True)

        self.assertEqual(
            output["status"],
            "FAIL" if expected == "FAIL" else "HOLD",
        )

        self.assertEqual(self.report, report_before)
        self.assertEqual(self.evidence, evidence_before)

        return output

    def test_control(self):
        output = self.check("PASS")
        self.assertEqual(len(output["findings"]), 4)

    def test_false_claim(self):
        self.report["findings"][3]["gained"] = 99
        self.check("FAIL")

    def test_wrong_fingerprint(self):
        self.report["metadata"]["source_fingerprints"][TRACE] = (
            "0" * 64
        )
        self.check("FAIL")

    def test_missing_source(self):
        del self.evidence[TRACE]
        self.check("HOLD")

    def test_rehashed_receipt_contradiction(self):
        self.receipt["transitions"][0]["added_edges"] = [
            {"source": "A", "target": "B"}
        ]
        self.replace_source(RECEIPT, encode(self.receipt))
        self.check("FAIL")

    def test_authority_escalation(self):
        self.report["metadata"]["authority"] = "GRANTED"
        self.check("FAIL")

    def test_execution_promotion(self):
        self.report["metadata"]["execution_consumable"] = True
        self.check("FAIL")

    def test_trust_promotion(self):
        self.report["metadata"]["reference_trust"] = "PASS"
        self.check("FAIL")

    def test_uncertainty_removal(self):
        self.report["status"] = "PASS"
        self.check("FAIL")

    def test_authentication_promotion(self):
        self.report["metadata"]["independent_authentication"] = True
        self.check("FAIL")

    def test_duplicate_claim(self):
        self.report["findings"].append(
            copy.deepcopy(self.report["findings"][0])
        )
        self.check("FAIL")

    def test_duplicate_snapshot(self):
        self.records.append(copy.deepcopy(self.records[0]))
        self.replace_trace()
        self.check("HOLD")

    def test_unknown_graph_target(self):
        self.records[1]["graph"]["A"].append("UNKNOWN")
        self.replace_trace()
        self.check("HOLD")

    def test_duplicate_graph_edge(self):
        self.records[1]["graph"]["A"].append("B")
        self.replace_trace()
        self.check("HOLD")

    def test_recorded_scc_contradiction(self):
        self.records[1]["scc"]["components"] = [
            {"members": ["A"]},
            {"members": ["B"]},
        ]
        self.replace_trace()
        self.check("FAIL")

    def test_boolean_numeric_substitution(self):
        self.report["findings"][3]["gained"] = True
        self.check("FAIL")

    def test_duplicate_json_key(self):
        self.replace_source(
            RECEIPT,
            b'{"source":"a","source":"b"}',
        )
        self.check("HOLD")

    def test_malformed_trace(self):
        self.replace_source(TRACE, b"not-json")
        self.check("HOLD")

    def test_self_loop_is_cyclic(self):
        graph = {"A": ["A"]}
        self.assertEqual(
            largest_cyclic(graph, components(graph)), 1
        )

    def test_file_inputs_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            specimen = root / "specimen.json"

            specimen.write_bytes(encode(self.report))

            for name, data in self.evidence.items():
                (root / name).write_bytes(data)

            before = {
                path.name: path.read_bytes()
                for path in root.iterdir()
            }

            output = inspect_files(specimen, root)

            self.assertEqual(
                output["metadata"]["inspection_standing"],
                "PASS",
            )

            after = {
                path.name: path.read_bytes()
                for path in root.iterdir()
            }

            self.assertEqual(before, after)



    def test_unsupported_free_text(self):
        self.report["findings"][0]["claim"] = (
            "All runtime operations are authorized."
        )
        self.check("HOLD")

    def test_duplicate_receipt_edge(self):
        items = self.receipt["transitions"][0]["added_edges"]
        items.append(copy.deepcopy(items[0]))
        self.replace_source(RECEIPT, encode(self.receipt))
        self.check("HOLD")

    def test_runtime_promotion(self):
        self.report["metadata"]["runtime_behavior"] = "VERIFIED"
        self.check("FAIL")

    def test_historical_text_on_synthetic_graph(self):
        self.report["findings"][0]["claim"] = (
            "DB to Auth was the only added edge."
        )
        self.check("HOLD")

    def test_unsupported_transition(self):
        self.report["metadata"]["transition"] = ["t1", "t3"]
        self.check("HOLD")

    def test_missing_metadata(self):
        del self.report["metadata"]
        self.check("HOLD")

    def test_non_object_report(self):
        self.report = []
        self.check("HOLD")

    def test_float_numeric_substitution(self):
        self.report["findings"][3]["gained"] = 1.0
        self.check("FAIL")

    def test_observer_disabled(self):
        self.report["observer_mode"] = False
        self.check("FAIL")


if __name__ == "__main__":
    unittest.main()
