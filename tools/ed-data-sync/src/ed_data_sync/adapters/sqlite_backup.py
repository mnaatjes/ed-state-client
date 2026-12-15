"""Phase 1 SQLite online-backup acquisition adapter (INV-STG-03)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from ed_data_sync.models import AdapterMetadata, SourceSpec, StagingError

_SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_identifier(ident: str, label: str) -> str:
    if not _SAFE_IDENT_RE.match(ident):
        raise StagingError(f"Unsafe SQL identifier for {label}: {ident!r}")
    return ident


class SqliteBackupAdapter:
    """Acquires SQLite snapshots via read-only URI and sqlite3.Connection.backup()."""

    name: str = "sqlite_backup"

    def acquire(
        self,
        source: SourceSpec,
        origin_uri: str,
        dest_tmp: Path,
    ) -> AdapterMetadata:
        origin_path = Path(origin_uri)
        if not origin_path.exists():
            raise StagingError(f"SQLite origin not found for source '{source.name}': {origin_path}")
        if not origin_path.is_file():
            raise StagingError(
                f"SQLite origin is not a regular file for source '{source.name}': {origin_path}"
            )

        ro_uri = f"file:{origin_path.as_posix()}?mode=ro"
        try:
            src_conn = sqlite3.connect(ro_uri, uri=True, timeout=10.0)
        except sqlite3.Error as exc:
            raise StagingError(
                f"Failed to open SQLite origin read-only ({origin_path}): {exc}"
            ) from exc

        try:
            dst_conn = sqlite3.connect(str(dest_tmp))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        except sqlite3.Error as exc:
            raise StagingError(
                f"SQLite online backup failed for source '{source.name}': {exc}"
            ) from exc
        finally:
            src_conn.close()

        return self._inspect_snapshot(source, dest_tmp)

    def _inspect_snapshot(self, source: SourceSpec, snapshot_path: Path) -> AdapterMetadata:
        conn = sqlite3.connect(f"file:{snapshot_path.as_posix()}?mode=ro", uri=True)
        try:
            cur = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            existing_tables = {str(row[0]) for row in cur.fetchall()}

            missing = [t for t in source.required_tables if t not in existing_tables]
            if missing:
                raise StagingError(
                    f"Snapshot for '{source.name}' missing required table(s): {missing}. "
                    f"Found: {sorted(existing_tables)}"
                )

            primary_table = source.primary_table or (
                source.required_tables[0] if source.required_tables else None
            )
            if primary_table is None:
                return AdapterMetadata(
                    row_count=None,
                    producer_versions=(),
                    min_timestamp_utc=None,
                    max_timestamp_utc=None,
                )

            tbl = _validate_identifier(primary_table, "primary_table")
            row_count_row = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()
            row_count = int(row_count_row[0]) if row_count_row is not None else 0

            min_ts: str | None = None
            max_ts: str | None = None
            if source.timestamp_column:
                ts_col = _validate_identifier(source.timestamp_column, "timestamp_column")
                ts_row = conn.execute(
                    f"SELECT MIN({ts_col}), MAX({ts_col}) FROM {tbl} WHERE {ts_col} IS NOT NULL"
                ).fetchone()
                if ts_row is not None:
                    min_ts = str(ts_row[0]) if ts_row[0] is not None else None
                    max_ts = str(ts_row[1]) if ts_row[1] is not None else None

            versions: tuple[str, ...] = ()
            if source.version_column:
                ver_col = _validate_identifier(source.version_column, "version_column")
                ver_rows = conn.execute(
                    f"SELECT DISTINCT {ver_col} FROM {tbl} "
                    f"WHERE {ver_col} IS NOT NULL AND {ver_col} != '' ORDER BY {ver_col}"
                ).fetchall()
                versions = tuple(str(r[0]) for r in ver_rows)

            return AdapterMetadata(
                row_count=row_count,
                producer_versions=versions,
                min_timestamp_utc=min_ts,
                max_timestamp_utc=max_ts,
            )
        except sqlite3.Error as exc:
            raise StagingError(
                f"Failed to inspect staged SQLite snapshot for '{source.name}': {exc}"
            ) from exc
        finally:
            conn.close()
