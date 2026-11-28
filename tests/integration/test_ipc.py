"""Integration test for QLocalServer single-instance batch collector."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING
from uuid import uuid4

from autosmartrename.adapters.ipc import SingleInstanceCollector, try_send_to_primary

if TYPE_CHECKING:
    from pathlib import Path

    from pytestqt.qtbot import QtBot


def test_single_instance_collector_coalesces_rapid_sends(qtbot: QtBot, tmp_path: Path) -> None:
    pipe_name = f"asr-test-{uuid4().hex[:10]}"
    collector = SingleInstanceCollector(
        pipe_name,
        debounce_ms=200,
        logger=logging.getLogger("test.ipc"),
    )
    f1 = tmp_path / "one.png"
    f2 = tmp_path / "two.png"
    f3 = tmp_path / "three.png"

    assert collector.start([f1])
    results: list[bool] = []

    def send_burst() -> None:
        results.append(try_send_to_primary(pipe_name, [f2]))
        results.append(try_send_to_primary(pipe_name, [f3]))

    try:
        sender = threading.Thread(target=send_burst, daemon=True)
        with qtbot.waitSignal(collector.batch_ready, timeout=3000) as blocker:
            sender.start()
        sender.join(timeout=2.0)

        assert results == [True, True]
        received = blocker.args[0]
        assert received[0] == f1
        assert set(received) == {f1, f2, f3}
    finally:
        collector.stop()
