"""Stage 3: Deterministic statistical profile resolver (SDD 0003)."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict

from ed_corpus_miner.models import (
    BitCooccurrence,
    EventStat,
    ExtractedCorpus,
    RawEventSample,
    ResolvedProfile,
)

JOURNAL_TOPIC = "telemetry.journal"
STATUS_TOPIC = "telemetry.status"
SNAPSHOT_TOPIC = "telemetry.snapshot"

STATUS_FLAGS_WIDTH = 32
STATUS_FLAGS2_WIDTH = 32


def _accumulate_bits(
    mask: int | None,
    width: int,
    bit_counts: Counter[int],
    pair_counts: Counter[tuple[int, int]],
) -> None:
    if mask is None or mask < 0:
        return
    active_bits = [b for b in range(width) if (mask >> b) & 1]
    for b in active_bits:
        bit_counts[b] += 1
    n = len(active_bits)
    for idx_i in range(n):
        bi = active_bits[idx_i]
        for idx_j in range(idx_i + 1, n):
            pair_counts[(bi, active_bits[idx_j])] += 1


def _build_bit_cooccurrence(
    bit_counts: Counter[int],
    pair_counts: Counter[tuple[int, int]],
) -> BitCooccurrence:
    return BitCooccurrence(
        bit_counts={str(b): bit_counts[b] for b in sorted(bit_counts.keys())},
        pair_counts={
            f"{i}:{j}": pair_counts[(i, j)]
            for i, j in sorted(pair_counts.keys())
            if pair_counts[(i, j)] > 0
        },
    )


def _compute_stats_map(
    timestamps_by_event: dict[str, list[float]],
    field_counts_by_event: dict[str, Counter[str]],
    span_hours: float,
) -> dict[str, EventStat]:
    stats: dict[str, EventStat] = {}
    for ev_name in sorted(timestamps_by_event.keys()):
        ts_list = timestamps_by_event[ev_name]
        count = len(ts_list)
        cadence = round(count / span_hours, 6) if span_hours > 0.0 else 0.0

        if count >= 2:
            intervals = [ts_list[i + 1] - ts_list[i] for i in range(count - 1)]
            median_dt: float | None = round(float(statistics.median(intervals)), 3)
        else:
            median_dt = None

        field_rates = {
            fname: round(fcount / count, 6)
            for fname, fcount in sorted(field_counts_by_event[ev_name].items())
        }

        stats[ev_name] = EventStat(
            event_name=ev_name,
            count=count,
            cadence_per_hour=cadence,
            median_interval_sec=median_dt,
            field_presence_rates=field_rates,
        )
    return stats


def resolve_profile(extracted: ExtractedCorpus) -> ResolvedProfile:
    """Compute anonymized cadence, field presence, transitions, triggers, and bit co-occurrence."""
    samples = extracted.samples
    trigger_window = extracted.manifest.config.snapshot_trigger_window_sec

    # Stable chronological sort (tiebreaker is original row order)
    ordered = sorted(enumerate(samples), key=lambda pair: (pair[1].timestamp_sec, pair[0]))

    event_timestamps: dict[str, list[float]] = defaultdict(list)
    event_field_counts: dict[str, Counter[str]] = defaultdict(Counter)
    snapshot_timestamps: dict[str, list[float]] = defaultdict(list)
    snapshot_field_counts: dict[str, Counter[str]] = defaultdict(Counter)
    transition_counter: Counter[str] = Counter()
    trigger_counter: Counter[str] = Counter()

    flags_bits: Counter[int] = Counter()
    flags_pairs: Counter[tuple[int, int]] = Counter()
    flags2_bits: Counter[int] = Counter()
    flags2_pairs: Counter[tuple[int, int]] = Counter()

    journal_rows = 0
    status_rows = 0
    snapshot_rows = 0

    prev_journal: RawEventSample | None = None

    for _idx, sample in ordered:
        if sample.topic == SNAPSHOT_TOPIC:
            snapshot_rows += 1
            snapshot_timestamps[sample.event_name].append(sample.timestamp_sec)
            for field_name in sample.present_fields:
                snapshot_field_counts[sample.event_name][field_name] += 1
            if prev_journal is not None:
                dt = sample.timestamp_sec - prev_journal.timestamp_sec
                if 0.0 <= dt <= trigger_window:
                    trigger_counter[f"{prev_journal.event_name} -> {sample.event_name}"] += 1
            continue

        event_timestamps[sample.event_name].append(sample.timestamp_sec)
        for field_name in sample.present_fields:
            event_field_counts[sample.event_name][field_name] += 1

        if sample.topic == JOURNAL_TOPIC:
            journal_rows += 1
            if prev_journal is not None:
                transition_counter[f"{prev_journal.event_name} -> {sample.event_name}"] += 1
            prev_journal = sample
        elif sample.topic == STATUS_TOPIC:
            status_rows += 1
            _accumulate_bits(sample.flags_int, STATUS_FLAGS_WIDTH, flags_bits, flags_pairs)
            _accumulate_bits(sample.flags2_int, STATUS_FLAGS2_WIDTH, flags2_bits, flags2_pairs)

    if len(ordered) >= 2:
        min_ts = ordered[0][1].timestamp_sec
        max_ts = ordered[-1][1].timestamp_sec
        span_hours = max(0.0, (max_ts - min_ts) / 3600.0)
    else:
        span_hours = 0.0

    event_stats = _compute_stats_map(event_timestamps, event_field_counts, span_hours)
    snapshot_stats = _compute_stats_map(snapshot_timestamps, snapshot_field_counts, span_hours)

    summary: dict[str, int | float] = {
        "distinct_events": len(event_stats),
        "distinct_snapshots": len(snapshot_stats),
        "distinct_transitions": len(transition_counter),
        "excluded_control_rows": extracted.excluded_control_rows,
        "journal_rows": journal_rows,
        "malformed_rows": extracted.malformed_rows,
        "mined_rows": len(samples),
        "observation_span_hours": round(span_hours, 6),
        "snapshot_rows": snapshot_rows,
        "status_rows": status_rows,
        "total_rows_scanned": extracted.total_rows_scanned,
    }

    return ResolvedProfile(
        manifest=extracted.manifest,
        event_stats=event_stats,
        snapshot_stats=snapshot_stats,
        transition_pairs=dict(sorted(transition_counter.items())),
        snapshot_triggers=dict(sorted(trigger_counter.items())),
        status_flags_cooccurrence=_build_bit_cooccurrence(flags_bits, flags_pairs),
        status_flags2_cooccurrence=_build_bit_cooccurrence(flags2_bits, flags2_pairs),
        summary=summary,
    )
