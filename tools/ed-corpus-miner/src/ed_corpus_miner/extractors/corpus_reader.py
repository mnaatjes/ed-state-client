"""Stage 2: Pure read-only SQLite scanner over staged corpus_cache snapshots (SDD 0003)."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from ed_corpus_miner.models import (
    ExtractedCorpus,
    MinerError,
    RawEventSample,
    ValidatedInputManifest,
)

STATUS_TOPIC = "telemetry.status"


def _parse_timestamp_sec(raw_ts: str) -> float | None:
    text = raw_ts.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _as_non_neg_int(val: object) -> int | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, int) and val >= 0:
        return val
    return None


def extract_corpus(manifest: ValidatedInputManifest) -> ExtractedCorpus:
    """Scan raw_telemetry_events strictly read-only without retaining raw payloads."""
    excluded = frozenset(manifest.config.excluded_topics)
    uri = f"file:{manifest.snapshot_path.as_posix()}?mode=ro"

    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise MinerError(
            f"Failed to open snapshot read-only ({manifest.evidence.snapshot_id}): {exc}"
        ) from exc

    samples: list[RawEventSample] = []
    total_rows_scanned = 0
    excluded_control_rows = 0
    malformed_rows = 0

    try:
        cursor = conn.execute(
            "SELECT rowid, topic, timestamp, payload_json "
            "FROM raw_telemetry_events "
            "ORDER BY timestamp ASC, rowid ASC"
        )
        for _rowid, topic, raw_ts, payload_json in cursor:
            total_rows_scanned += 1
            if not isinstance(topic, str) or topic in excluded:
                excluded_control_rows += 1
                continue

            if not isinstance(payload_json, str) or not isinstance(raw_ts, str):
                malformed_rows += 1
                continue

            ts_sec = _parse_timestamp_sec(raw_ts)
            if ts_sec is None:
                malformed_rows += 1
                continue

            try:
                payload = json.loads(payload_json)
            except json.JSONDecodeError:
                malformed_rows += 1
                continue

            if not isinstance(payload, dict):
                malformed_rows += 1
                continue

            raw_event = payload.get("event")
            if isinstance(raw_event, str) and raw_event.strip():
                event_name = raw_event.strip()
            elif topic == STATUS_TOPIC:
                event_name = "Status"
            else:
                malformed_rows += 1
                continue

            present_fields = tuple(sorted(k for k, v in payload.items() if v is not None))
            flags_int = _as_non_neg_int(payload.get("Flags"))
            flags2_int = _as_non_neg_int(payload.get("Flags2"))

            samples.append(
                RawEventSample(
                    topic=topic,
                    event_name=event_name,
                    timestamp_sec=ts_sec,
                    present_fields=present_fields,
                    flags_int=flags_int,
                    flags2_int=flags2_int,
                )
            )
    except sqlite3.Error as exc:
        raise MinerError(
            f"SQLite scan error in snapshot ({manifest.evidence.snapshot_id}): {exc}"
        ) from exc
    finally:
        conn.close()

    return ExtractedCorpus(
        manifest=manifest,
        samples=tuple(samples),
        total_rows_scanned=total_rows_scanned,
        excluded_control_rows=excluded_control_rows,
        malformed_rows=malformed_rows,
    )
