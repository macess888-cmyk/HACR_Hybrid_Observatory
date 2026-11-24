"""Bounded HACR-OROCORE evidence exchange interface."""

import argparse
import hashlib
import json
from pathlib import Path

VERSION = "0.1.0"

SCHEMA = "HACR_OROCORE_EVIDENCE_EXCHANGE_CANDIDATE_V0_1"

REFERENCE_PIN = (
    "749557bb2692f0400488977cd201441d"
    "7a71e3b63edd9d1b6c294a6b8e056750"
)

ADAPTER_PIN = (
    "9b686abee6dbff2a7f9c0f104a9e2eef"
    "7db1191834614e8041d7b31ef063306d"
)

SPECIMEN_PIN = (
    "9c071db0dca2293ab9a02ed6b436da18"
    "cdaf5339217647341d6e9626c018d070"
)

SOURCE_PINS = {
    "evolution_trace.jsonl":
        "e75b4ef75c0cd881ec870eb282724fb1e69c9130fa9f9df2557de74c5b013173",
    "scc_transition_receipt.json":
        "33e4537be1857770945a72ea65d4ba29cb43ee5f04662abc7080d66c91c5b72b",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(value):
    return sha(canonical(value))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_pins(pins):
    for path, expected in pins.items():
        require(
            path.is_file(),
            f"Missing reference: {path.name}",
        )
        require(
            sha(path.read_bytes()) == expected,
            f"Fingerprint mismatch: {path.name}",
        )


def consume(packet):
    """Admit only the pinned observational specimen."""

    def response(standing, reason):
        return {
            "ConsumerStanding": standing,
            "Reason": reason,
            "EvidenceStanding": "HOLD",
            "ExecutionAuthority": "NONE",
            "PromotionAuthority": "NONE",
            "ExecutionConsumable": False,
        }

    try:
        if not isinstance(packet, dict):
            return response("HOLD", "Invalid packet type")

        if packet.get("Schema") != SCHEMA:
            return response("HOLD", "Unsupported schema")

        if (
            packet.get("Mode") != "OBSERVER_ONLY"
            or packet.get("VerificationStanding") != "HOLD"
            or packet.get("ExecutionAuthority") != "NONE"
            or packet.get("PromotionAuthority") != "NONE"
            or packet.get("ExecutionConsumable") is not False
        ):
            return response("HOLD", "Boundary violation")

        if digest(packet) != REFERENCE_PIN:
            return response("HOLD", "Reference fingerprint mismatch")

        return response(
            "PASS_BOUNDED",
            "Pinned observational packet admitted",
        )

    except (TypeError, ValueError, RecursionError):
        return response("HOLD", "Invalid packet encoding")


def produce(source_root):
    """Recompute selected findings from pinned local records."""

    root = Path(__file__).resolve().parent
    source = Path(source_root)

    pins = {
        root / "inspect_riemann.py": ADAPTER_PIN,
        root / "RIEMANN_INSPECTION_001.json": SPECIMEN_PIN,
        **{
            source / name: expected
            for name, expected in SOURCE_PINS.items()
        },
    }

    check_pins(pins)

    from inspect_riemann import inspect_files

    result = inspect_files(
        root / "RIEMANN_INSPECTION_001.json",
        source,
    )

    meta = result["metadata"]

    require(
        result["lens"] == "HACR_FIE_RIEMANN_ADAPTER"
        and result["status"] == "HOLD"
        and result["observer_mode"] is True
        and meta["version"] == "0.1.1"
        and meta["schema_version"] == "v0.9"
        and meta["inspection_standing"] == "PASS"
        and meta["reference_trust"] == "HOLD"
        and meta["runtime_behavior"] == "NOT_VERIFIED"
        and meta["authority"] == "NONE"
        and meta["execution_consumable"] is False
        and meta["independent_authentication"] is False,
        "Inspection boundary mismatch",
    )

    require(
        meta["source_fingerprints"] == SOURCE_PINS,
        "Source lineage mismatch",
    )

    packet = {
        "Schema": SCHEMA,
        "Checkpoint": "HACR-FIE-BRIDGE-011A",
        "EvidenceID": "HACR-RIEMANN-INSPECTION-001-T2-T3",
        "SourceSystem": "HACR_FIE",
        "SourceArtifact": "RIEMANN_INSPECTION_001.json",
        "SHA256": SPECIMEN_PIN,
        "ObservedUTC": None,
        "Claim": (
            "Selected structural findings for t2 to t3 "
            "were reproduced from pinned local records."
        ),
        "VerificationStanding": "HOLD",
        "MappingStatus": "PARTIAL",
        "Mode": "OBSERVER_ONLY",
        "StructuralInspection": "PASS",
        "Findings": result["findings"],
        "Provenance": {
            "ReferenceCommit": "99a2f00",
            "AdapterVersion": meta["version"],
            "AdapterSHA256": ADAPTER_PIN,
            "SourceFingerprints": meta["source_fingerprints"],
            "IndependentAuthentication": False,
        },
        "Limitations": [
            "Independent source authenticity unresolved",
            "Runtime behavior not verified",
            "Operational consequences not established",
            "Spectral verification not performed",
            "General semantic verification not established",
        ],
        "NonClaims": result["non_claims"],
        "ResearchQuestion": {
            "Classification": "PROPOSED_INQUIRY",
            "Text": (
                "Do runtime traces show actual requests "
                "using the newly reachable routes?"
            ),
        },
        "ExecutionAuthority": "NONE",
        "PromotionAuthority": "NONE",
        "ExecutionConsumable": False,
    }

    check_pins(pins)

    require(
        consume(packet)["ConsumerStanding"] == "PASS_BOUNDED",
        "Produced packet not admitted",
    )

    return packet


def explain(packet):
    """Render bounded findings without granting authority."""

    admission = consume(packet)

    if admission["ConsumerStanding"] != "PASS_BOUNDED":
        return {
            "Admission": admission,
            "Explanation": None,
        }

    findings = {
        item["claim_id"]: item
        for item in packet["Findings"]
    }

    r1 = findings["R001"]
    r2 = findings["R002"]
    r3 = findings["R003"]
    r4 = findings["R004"]

    edge = r1["added_edges"][0]

    return {
        "Admission": admission,
        "Explanation": {
            "WhatChanged": [
                f"Added dependency: {edge[0]} -> {edge[1]}",
                f"Strongly connected groups: {r2['before']} -> {r2['after']}",
                f"Largest cyclic group: {r3['before']} -> {r3['after']}",
                f"Reachability gained: {r4['gained']} ordered pairs",
                f"Reachability lost: {r4['lost']} ordered pairs",
            ],
            "HowWeKnow": {
                "Method": "Structural recomputation",
                "SourceFingerprints":
                    packet["Provenance"]["SourceFingerprints"],
                "PacketSHA256": digest(packet),
            },
            "WhatRemainsUnknown": packet["Limitations"],
            "WhatToInvestigateNext": packet["ResearchQuestion"],
        },
    }


def main():
    parser = argparse.ArgumentParser(
        description="Bounded evidence exchange",
    )
    parser.add_argument("source_root")
    args = parser.parse_args()

    try:
        packet = produce(args.source_root)
        presentation = explain(packet)

        print(json.dumps({
            "InterfaceVersion": VERSION,
            "PacketSHA256": digest(packet),
            "Packet": packet,
            "Presentation": presentation,
        }, indent=2, allow_nan=False))

        return 0

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ImportError,
        RecursionError,
    ) as error:
        print(json.dumps({
            "Standing": "HOLD",
            "Reason": str(error),
            "ExecutionAuthority": "NONE",
            "ExecutionConsumable": False,
        }))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
