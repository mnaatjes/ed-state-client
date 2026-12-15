"""Stage 3: Contradiction fail-fast validator, clearing masks, and candidate discovery."""

from __future__ import annotations

from ed_mutex_resolver.models import (
    CandidateMutexPair,
    EmpiricalBitStats,
    ExtractedFlags,
    FlagBitInfo,
    MutexError,
    ResolvedMutexGroup,
    ResolvedMutexMatrix,
    UnmappedObservedBit,
)


def _discover_candidates(
    bitmask: str,
    inventory: dict[str, FlagBitInfo],
    empirical: EmpiricalBitStats,
    declared_pairs: set[tuple[int, int]],
) -> list[CandidateMutexPair]:
    by_bit = {info.bit_index: info for info in inventory.values()}
    observed_bits = sorted(b for b, cnt in empirical.bit_counts.items() if cnt > 0 and b in by_bit)

    candidates: list[CandidateMutexPair] = []
    n = len(observed_bits)
    for idx_i in range(n):
        bi = observed_bits[idx_i]
        for idx_j in range(idx_i + 1, n):
            bj = observed_bits[idx_j]
            pair = (bi, bj)
            if pair in declared_pairs:
                continue
            if empirical.pair_counts.get(pair, 0) == 0:
                info_a = by_bit[bi]
                info_b = by_bit[bj]
                candidates.append(
                    CandidateMutexPair(
                        bitmask=bitmask,
                        flag_a=info_a.name,
                        bit_a=bi,
                        count_a=empirical.bit_counts[bi],
                        flag_b=info_b.name,
                        bit_b=bj,
                        count_b=empirical.bit_counts[bj],
                    )
                )
    return candidates


def _discover_unmapped_bits(
    bitmask: str,
    inventory: dict[str, FlagBitInfo],
    empirical: EmpiricalBitStats,
) -> list[UnmappedObservedBit]:
    known_bits = {info.bit_index for info in inventory.values()}
    unmapped: list[UnmappedObservedBit] = []
    for bit_idx, count in sorted(empirical.bit_counts.items()):
        if count > 0 and bit_idx not in known_bits:
            unmapped.append(
                UnmappedObservedBit(
                    bitmask=bitmask,
                    bit_index=bit_idx,
                    value=1 << bit_idx,
                    observed_count=count,
                )
            )
    return unmapped


def resolve_mutex_matrix(extracted: ExtractedFlags) -> ResolvedMutexMatrix:
    """Validate curated mutex groups against schema & empirical co-occurrence (fail-fast)."""
    resolved_groups: list[ResolvedMutexGroup] = []
    declared_pairs_f1: set[tuple[int, int]] = set()
    declared_pairs_f2: set[tuple[int, int]] = set()
    clear_masks_f1: dict[str, int] = {}
    clear_masks_f2: dict[str, int] = {}

    for spec in extracted.inputs.specs:
        if spec.bitmask == "StatusFlags":
            inventory = extracted.status_flags
            empirical = extracted.empirical_flags
            declared_pairs = declared_pairs_f1
            global_clear = clear_masks_f1
        else:
            inventory = extracted.status_flags2
            empirical = extracted.empirical_flags2
            declared_pairs = declared_pairs_f2
            global_clear = clear_masks_f2

        members: list[FlagBitInfo] = []
        for flag_name in spec.flags:
            info = inventory.get(flag_name)
            if info is None:
                raise MutexError(
                    f"Group '{spec.name}' references unknown {spec.bitmask} flag '{flag_name}' "
                    f"(not defined in ed-models=={extracted.inputs.ed_models_version})."
                )
            members.append(info)

        # Fail-fast empirical contradiction check for every unordered pair in the group
        for idx_i in range(len(members)):
            mi = members[idx_i]
            for idx_j in range(idx_i + 1, len(members)):
                mj = members[idx_j]
                pair = (min(mi.bit_index, mj.bit_index), max(mi.bit_index, mj.bit_index))
                co_count = empirical.pair_counts.get(pair, 0)
                if co_count > 0:
                    raise MutexError(
                        f"Empirical contradiction in group '{spec.name}' ({spec.bitmask}): "
                        f"'{mi.name}' (bit {mi.bit_index}) and '{mj.name}' (bit {mj.bit_index}) "
                        f"co-occurred {co_count} time(s) in staged gameplay telemetry."
                    )
                declared_pairs.add(pair)

        group_mask = 0
        for m in members:
            group_mask |= m.value

        group_clear: dict[str, int] = {}
        for m in members:
            peer_mask = group_mask ^ m.value
            group_clear[m.name] = peer_mask
            global_clear[m.name] = global_clear.get(m.name, 0) | peer_mask

        observed_members = sum(1 for m in members if empirical.bit_counts.get(m.bit_index, 0) > 0)

        resolved_groups.append(
            ResolvedMutexGroup(
                name=spec.name,
                bitmask=spec.bitmask,
                description=spec.description,
                flags=tuple(m.name for m in members),
                bit_indices=tuple(m.bit_index for m in members),
                group_mask=group_mask,
                clear_masks=dict(sorted(group_clear.items())),
                observed_member_count=observed_members,
            )
        )

    candidates = [
        *_discover_candidates(
            "StatusFlags",
            extracted.status_flags,
            extracted.empirical_flags,
            declared_pairs_f1,
        ),
        *_discover_candidates(
            "StatusFlags2",
            extracted.status_flags2,
            extracted.empirical_flags2,
            declared_pairs_f2,
        ),
    ]
    unmapped = [
        *_discover_unmapped_bits("StatusFlags", extracted.status_flags, extracted.empirical_flags),
        *_discover_unmapped_bits(
            "StatusFlags2", extracted.status_flags2, extracted.empirical_flags2
        ),
    ]

    summary = {
        "candidate_mutex_pairs": len(candidates),
        "declared_groups": len(resolved_groups),
        "empirical_contradictions": 0,
        "status_flags2_clear_rules": len(clear_masks_f2),
        "status_flags2_groups": sum(1 for g in resolved_groups if g.bitmask == "StatusFlags2"),
        "status_flags_clear_rules": len(clear_masks_f1),
        "status_flags_groups": sum(1 for g in resolved_groups if g.bitmask == "StatusFlags"),
        "unmapped_observed_bits": len(unmapped),
    }

    return ResolvedMutexMatrix(
        inputs=extracted.inputs,
        groups=tuple(resolved_groups),
        status_flags_clear_masks=dict(sorted(clear_masks_f1.items())),
        status_flags2_clear_masks=dict(sorted(clear_masks_f2.items())),
        candidate_pairs=tuple(candidates),
        unmapped_observed_bits=tuple(unmapped),
        summary=summary,
    )
