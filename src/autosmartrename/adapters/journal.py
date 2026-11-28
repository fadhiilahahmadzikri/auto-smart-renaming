"""Streamed JSON Lines journal adapter for transactional recovery and undo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from autosmartrename.core.enums import JournalStatus
from autosmartrename.core.models import JournalBatch, RenamePair
from autosmartrename.errors import ErrorCode, ExecutionError

if TYPE_CHECKING:
    from collections.abc import Iterable

_KEY_BATCH_ID = "batch_id"
_KEY_TIMESTAMP = "timestamp_iso"
_KEY_STATUS = "status"
_KEY_PAIRS = "pairs"
_KEY_OLD = "old"
_KEY_NEW = "new"


def _serialize_batch(batch: JournalBatch) -> str:
    payload = {
        _KEY_BATCH_ID: batch.batch_id,
        _KEY_TIMESTAMP: batch.timestamp_iso,
        _KEY_STATUS: batch.status.value,
        _KEY_PAIRS: [
            {_KEY_OLD: str(pair.old_path), _KEY_NEW: str(pair.new_path)} for pair in batch.pairs
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_batch(line: str) -> JournalBatch | None:
    stripped = line.strip()
    if not stripped:
        return None
    raw = json.loads(stripped)
    pairs = tuple(
        RenamePair(old_path=Path(item[_KEY_OLD]), new_path=Path(item[_KEY_NEW]))
        for item in raw.get(_KEY_PAIRS, ())
    )
    return JournalBatch(
        batch_id=str(raw[_KEY_BATCH_ID]),
        timestamp_iso=str(raw[_KEY_TIMESTAMP]),
        status=JournalStatus(str(raw[_KEY_STATUS])),
        pairs=pairs,
    )


class JsonLinesJournalAdapter:
    """Append-only JSONL journal with bounded retention."""

    def __init__(self, journal_path: Path, *, max_batches: int = 20) -> None:
        self._path = journal_path
        self._max_batches = max(1, max_batches)

    def record_intent(self, batch: JournalBatch) -> None:
        """Persist initial pending batch intent before filesystem renames begin."""
        self._append_batch(batch)

    def update_status(
        self,
        batch_id: str,
        status: JournalStatus,
        pairs: tuple[RenamePair, ...] | None = None,
    ) -> None:
        """Append updated batch state and compact when retained history grows."""
        existing = self._load_merged_ordered()
        target = next((item for item in existing if item.batch_id == batch_id), None)
        if target is None:
            raise ExecutionError(
                ErrorCode.EXECUTION_JOURNAL_FAILED,
                f"Batch not found in journal: {batch_id}",
                details={"batch_id": batch_id},
            )
        updated = JournalBatch(
            batch_id=target.batch_id,
            timestamp_iso=target.timestamp_iso,
            status=status,
            pairs=pairs if pairs is not None else target.pairs,
        )
        self._append_batch(updated)
        self._compact_if_needed()

    def list_batches(self, limit: int | None = None) -> tuple[JournalBatch, ...]:
        """Return retained batches ordered newest-first."""
        ordered = list(reversed(self._load_merged_ordered()))
        if limit is not None:
            ordered = ordered[:limit]
        return tuple(ordered)

    def latest_undoable(self) -> JournalBatch | None:
        """Return the newest applied or non-empty partial batch eligible for undo."""
        for batch in self.list_batches():
            if batch.status == JournalStatus.APPLIED and batch.pairs:
                return batch
            if batch.status == JournalStatus.PARTIAL and batch.pairs:
                return batch
        return None

    def _append_batch(self, batch: JournalBatch) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(f"{_serialize_batch(batch)}\n")
                handle.flush()
        except OSError as exc:
            raise ExecutionError(
                ErrorCode.EXECUTION_JOURNAL_FAILED,
                str(exc),
                details={"path": str(self._path)},
            ) from exc

    def _load_merged_ordered(self) -> list[JournalBatch]:
        if not self._path.exists():
            return []
        merged: dict[str, JournalBatch] = {}
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise ExecutionError(
                ErrorCode.EXECUTION_JOURNAL_FAILED,
                str(exc),
                details={"path": str(self._path)},
            ) from exc

        for line in lines:
            try:
                batch = _deserialize_batch(line)
            except (json.JSONDecodeError, KeyError, ValueError):
                continue
            if batch is not None:
                merged[batch.batch_id] = batch
        return list(merged.values())

    def _compact_if_needed(self) -> None:
        batches = self._load_merged_ordered()
        if len(batches) <= self._max_batches:
            return
        kept = batches[-self._max_batches :]
        self._rewrite_batches(kept)

    def _rewrite_batches(self, batches: Iterable[JournalBatch]) -> None:
        tmp_path = self._path.with_suffix(".jsonl.tmp")
        try:
            content = "".join(f"{_serialize_batch(batch)}\n" for batch in batches)
            tmp_path.write_text(content, encoding="utf-8")
            tmp_path.replace(self._path)
        except OSError as exc:
            raise ExecutionError(
                ErrorCode.EXECUTION_JOURNAL_FAILED,
                str(exc),
                details={"path": str(self._path)},
            ) from exc
