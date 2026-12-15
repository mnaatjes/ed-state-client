"""Stage 2: Pure loader extracting StatusFlags bit inventories and empirical co-occurrence."""

from __future__ import annotations

from ed_mutex_resolver.models import (
    EmpiricalBitStats,
    ExtractedFlags,
    FlagBitInfo,
    MutexError,
    ValidatedInputs,
)


def _parse_flag_inventory(raw_list: object, label: str) -> dict[str, FlagBitInfo]:
    if not isinstance(raw_list, list):
        raise MutexError(f"Schema catalog missing '{label}' list.")
    result: dict[str, FlagBitInfo] = {}
    for entry in raw_list:
        if not isinstance(entry, dict):
            continue
        name = str(entry["name"])
        result[name] = FlagBitInfo(
            bit_index=int(entry["bit_index"]),
            name=name,
            value=int(entry["value"]),
        )
    return result


def _parse_empirical_cooccurrence(raw_obj: object, label: str) -> EmpiricalBitStats:
    if not isinstance(raw_obj, dict):
        raise MutexError(f"Empirical profile missing '{label}' object.")
    raw_bits = raw_obj.get("bit_counts", {})
    raw_pairs = raw_obj.get("pair_counts", {})
    if not isinstance(raw_bits, dict) or not isinstance(raw_pairs, dict):
        raise MutexError(f"Invalid bit_counts/pair_counts in '{label}'.")

    bit_counts = {int(k): int(v) for k, v in raw_bits.items()}
    pair_counts: dict[tuple[int, int], int] = {}
    for pair_key, count in raw_pairs.items():
        parts = str(pair_key).split(":")
        if len(parts) != 2:
            continue
        a, b = int(parts[0]), int(parts[1])
        pair_counts[(min(a, b), max(a, b))] = int(count)

    return EmpiricalBitStats(bit_counts=bit_counts, pair_counts=pair_counts)


def load_flags(inputs: ValidatedInputs) -> ExtractedFlags:
    """Load StatusFlags/StatusFlags2 definitions and empirical bit co-occurrence matrices."""
    status_flags = _parse_flag_inventory(inputs.schema_payload.get("status_flags"), "status_flags")
    status_flags2 = _parse_flag_inventory(
        inputs.schema_payload.get("status_flags2"), "status_flags2"
    )
    empirical_flags = _parse_empirical_cooccurrence(
        inputs.empirical_payload.get("status_flags_cooccurrence"),
        "status_flags_cooccurrence",
    )
    empirical_flags2 = _parse_empirical_cooccurrence(
        inputs.empirical_payload.get("status_flags2_cooccurrence"),
        "status_flags2_cooccurrence",
    )

    return ExtractedFlags(
        inputs=inputs,
        status_flags=status_flags,
        status_flags2=status_flags2,
        empirical_flags=empirical_flags,
        empirical_flags2=empirical_flags2,
    )
