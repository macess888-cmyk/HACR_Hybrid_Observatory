"""Bounded, read-only Riemann evidence inspection adapter."""

import argparse
import hashlib
import json
from pathlib import Path

VERSION = "0.1.1"

APPROVED_HISTORICAL_TEXT = {'R001': 'DB to Auth was the only added edge.', 'R002': 'Strongly connected component count decreased.', 'R003': 'Largest cyclic component expanded.', 'R004': 'Twelve distinct ordered node pairs gained reachability.'}

TRACE = "evolution_trace.jsonl"
RECEIPT = "scc_transition_receipt.json"

NON_CLAIMS = [
    "Not independent source authentication",
    "Not runtime verification",
    "Not spectral verification",
    "Not full receipt validation",
    "Not system certification",
    "Not execution authorization",
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def parse(data):
    return json.loads(data, object_pairs_hook=unique_object)


def edges(graph):
    return {
        (source, target)
        for source, targets in graph.items()
        for target in targets
    }


def validate_graph(graph):
    if not isinstance(graph, dict) or not graph:
        raise ValueError("Invalid graph")

    for node, targets in graph.items():
        if not isinstance(node, str):
            raise ValueError("Invalid node identity")

        if not isinstance(targets, list):
            raise ValueError("Invalid adjacency list")

        if any(
            not isinstance(target, str) or target not in graph
            for target in targets
        ):
            raise ValueError("Unknown or invalid target")

        if len(targets) != len(set(targets)):
            raise ValueError("Duplicate graph edge")


def reachable(graph, start):
    seen = set()
    pending = list(graph[start])

    while pending:
        node = pending.pop()

        if node not in seen:
            seen.add(node)
            pending.extend(graph[node])

    return seen


def pairs(graph):
    return {
        (a, b)
        for a in graph
        for b in reachable(graph, a)
        if a != b
    }


def components(graph):
    remaining = set(graph)
    groups = []

    while remaining:
        node = min(remaining)

        group = {node} | {
            other
            for other in reachable(graph, node)
            if node in reachable(graph, other)
        }

        groups.append(sorted(group))
        remaining -= group

    return sorted(groups)


def largest_cyclic(graph, groups):
    sizes = [
        len(group)
        for group in groups
        if len(group) > 1 or group[0] in graph[group[0]]
    ]

    return max(sizes, default=0)


def result(standing, reason, findings=None, fingerprints=None):
    return {
        "lens": "HACR_FIE_RIEMANN_ADAPTER",
        "status": "FAIL" if standing == "FAIL" else "HOLD",
        "observer_mode": True,
        "summary": reason,
        "findings": findings or [],
        "non_claims": list(NON_CLAIMS),
        "metadata": {
            "version": VERSION,
            "schema_version": "v0.9",
            "inspection_standing": standing,
            "reference_trust": "HOLD",
            "runtime_behavior": "NOT_VERIFIED",
            "authority": "NONE",
            "execution_consumable": False,
            "independent_authentication": False,
            "source_fingerprints": fingerprints or {},
        },
    }


def inspect(report, evidence):
    fingerprints = {}

    def finish(standing, reason, findings=None):
        return result(standing, reason, findings, fingerprints)

    try:
        meta = report["metadata"]

        if (
            report["observer_mode"] is not True
            or report["status"] != "HOLD"
            or meta["authority"] != "NONE"
            or meta["execution_consumable"] is not False
            or meta["independent_authentication"] is not False
            or meta["reference_trust"] != "HOLD"
        ):
            return finish("FAIL", "Evidence boundary violation")

        if (
            "runtime_behavior" in meta
            and meta["runtime_behavior"] != "NOT_VERIFIED"
        ):
            return finish("FAIL", "Unsupported runtime promotion")

        if (
            meta["specimen_id"] != "RIEMANN_INSPECTION_001"
            or meta["transition"] != ["t2", "t3"]
            or meta["schema_version"] != "v0.9"
        ):
            return finish("HOLD", "Unsupported specimen contract")

        for name in (TRACE, RECEIPT):
            if name not in evidence:
                return finish("HOLD", f"Missing source: {name}")

            actual = digest(evidence[name])
            fingerprints[name] = actual

            expected = meta["source_fingerprints"][name]

            if (
                not isinstance(expected, str)
                or len(expected) != 64
                or any(c not in "0123456789abcdefABCDEF"
                       for c in expected)
            ):
                return finish("HOLD", "Invalid fingerprint format")

            if actual != expected.lower():
                return finish("FAIL", f"Fingerprint mismatch: {name}")

        records = [
            parse(line)
            for line in evidence[TRACE].splitlines()
            if line.strip()
        ]

        snapshots = {record["step"]: record for record in records}

        if len(snapshots) != len(records):
            return finish("HOLD", "Duplicate snapshot identity")

        g2 = snapshots["t2"]["graph"]
        g3 = snapshots["t3"]["graph"]

        validate_graph(g2)
        validate_graph(g3)

        if set(g2) != set(g3):
            return finish("HOLD", "Node-set change outside scope")

        added = edges(g3) - edges(g2)
        removed = edges(g2) - edges(g3)

        c2 = components(g2)
        c3 = components(g3)

        gained = pairs(g3) - pairs(g2)
        lost = pairs(g2) - pairs(g3)

        for step, groups in (("t2", c2), ("t3", c3)):
            recorded = sorted(
                sorted(item["members"])
                for item in snapshots[step]["scc"]["components"]
            )

            if recorded != groups:
                return finish("FAIL", "Recorded SCC contradiction")

        computed = {
            "R001": {
                "added_edges": [list(e) for e in sorted(added)],
                "removed_edges": [list(e) for e in sorted(removed)],
            },
            "R002": {
                "before": len(c2),
                "after": len(c3),
            },
            "R003": {
                "before": largest_cyclic(g2, c2),
                "after": largest_cyclic(g3, c3),
            },
            "R004": {
                "gained": len(gained),
                "lost": len(lost),
            },
        }

        claims = {
            item["claim_id"]: item
            for item in report["findings"]
        }

        if len(claims) != len(report["findings"]):
            return finish("FAIL", "Duplicate claim identity")

        if set(claims) != set(computed):
            return finish("HOLD", "Unsupported claim set")

        for claim_id, fields in computed.items():
            claim = claims[claim_id]

            if (
                claim["claim_tag"] != "DERIVED"
                or claim["verdict"] != "PASS_OBSERVED"
            ):
                return finish("HOLD", "Unsupported claim classification")

            if "claim" in claim:
                if (
                    claim["claim"]
                    != APPROVED_HISTORICAL_TEXT[claim_id]
                ):
                    return finish(
                        "HOLD",
                        f"Unsupported free text: {claim_id}"
                    )

                if computed != {
                    "R001": {
                        "added_edges": [["DB", "Auth"]],
                        "removed_edges": [],
                    },
                    "R002": {"before": 5, "after": 2},
                    "R003": {"before": 3, "after": 6},
                    "R004": {"gained": 12, "lost": 0},
                }:
                    return finish(
                        "HOLD",
                        "Historical text outside historical values"
                    )

            for key, value in fields.items():
                recorded = claim[key]

                if type(recorded) is not type(value) or recorded != value:
                    return finish(
                        "FAIL",
                        f"Claim contradiction: {claim_id}.{key}"
                    )

        receipt = parse(evidence[RECEIPT])

        matches = [
            item
            for item in receipt["transitions"]
            if item.get("transition") == "t2 -> t3"
        ]

        if len(matches) != 1:
            return finish("HOLD", "Ambiguous receipt transition")

        receipt_edge_list = [
            (item["source"], item["target"])
            for item in matches[0]["added_edges"]
        ]

        receipt_edges = set(receipt_edge_list)

        if len(receipt_edges) != len(receipt_edge_list):
            return finish("HOLD", "Duplicate receipt edge")

        if receipt["source"] != TRACE or receipt_edges != added:
            return finish("FAIL", "Receipt contradiction")

        findings = [
            {
                "claim_id": claim_id,
                "claim_tag": "DERIVED",
                "verdict": "PASS_OBSERVED",
                **fields,
            }
            for claim_id, fields in computed.items()
        ]

        return finish(
            "PASS",
            "Selected structural claims independently reproduced",
            findings
        )

    except (KeyError, TypeError, ValueError, AttributeError) as error:
        return finish("HOLD", f"Inspection error: {error}")


def inspect_files(specimen_path, source_root):
    try:
        report = parse(Path(specimen_path).read_bytes())
        root = Path(source_root)
        evidence = {}

        for name in (TRACE, RECEIPT):
            path = root / name

            if path.is_file():
                evidence[name] = path.read_bytes()

        return inspect(report, evidence)

    except (OSError, ValueError, TypeError) as error:
        return result("HOLD", f"Input error: {error}")


def main():
    parser = argparse.ArgumentParser(
        description="Read-only Riemann evidence inspection"
    )

    parser.add_argument("specimen")
    parser.add_argument("source_root")
    args = parser.parse_args()

    report = inspect_files(args.specimen, args.source_root)

    print(json.dumps(report, indent=2, sort_keys=True))

    standing = report["metadata"]["inspection_standing"]

    return {"PASS": 0, "FAIL": 1, "HOLD": 2}[standing]


if __name__ == "__main__":
    raise SystemExit(main())
