"""Single-instance named-pipe IPC collector using PyQt6 QtNetwork."""

from __future__ import annotations

import getpass
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QByteArray, QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from autosmartrename.config.constants import (
    IPC_CONNECT_TIMEOUT_MS,
    IPC_PROTOCOL_VERSION,
    IPC_WRITE_TIMEOUT_MS,
)

if TYPE_CHECKING:
    import logging
    from collections.abc import Sequence

    from autosmartrename.meta import AppIdentity

_KEY_VERSION = "v"
_KEY_PATHS = "paths"
_PIPE_HASH_LEN = 12


def build_pipe_name(identity: AppIdentity) -> str:
    """Build a deterministic per-user local pipe name derived from app metadata."""
    user_digest = hashlib.sha256(getpass.getuser().encode("utf-8")).hexdigest()[:_PIPE_HASH_LEN]
    return f"{identity.app_id}-{user_digest}"


def encode_ipc_payload(paths: Sequence[Path]) -> bytes:
    """Encode a versioned newline-delimited UTF-8 JSON IPC frame."""
    payload = {
        _KEY_VERSION: IPC_PROTOCOL_VERSION,
        _KEY_PATHS: [str(path) for path in paths],
    }
    return f"{json.dumps(payload, ensure_ascii=False)}\n".encode()


def decode_ipc_line(line: str) -> tuple[Path, ...]:
    """Decode one newline-delimited IPC JSON frame into paths."""
    raw = json.loads(line)
    if not isinstance(raw, dict) or raw.get(_KEY_VERSION) != IPC_PROTOCOL_VERSION:
        return ()
    raw_paths = raw.get(_KEY_PATHS)
    if not isinstance(raw_paths, list):
        return ()
    return tuple(Path(item) for item in raw_paths if isinstance(item, str) and item)


def try_send_to_primary(pipe_name: str, paths: Sequence[Path]) -> bool:
    """Forward paths to an already-running primary instance, returning True if delivered."""
    socket = QLocalSocket()
    socket.connectToServer(pipe_name)
    if not socket.waitForConnected(IPC_CONNECT_TIMEOUT_MS):
        return False

    frame = QByteArray(encode_ipc_payload(paths))
    socket.write(frame)
    socket.flush()
    if socket.bytesToWrite() > 0:
        socket.waitForBytesWritten(IPC_WRITE_TIMEOUT_MS)
    socket.disconnectFromServer()
    return True


class SingleInstanceCollector(QObject):
    """Primary-instance local server collecting rapid shell launches into one debounced batch."""

    batch_ready = pyqtSignal(list, arguments=())

    def __init__(
        self,
        pipe_name: str,
        *,
        debounce_ms: int,
        logger: logging.Logger,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]  # PyQt6 6.12 stub types parent as Self
        self._pipe_name = pipe_name
        self._logger = logger
        self._pending_paths: list[Path] = []
        self._client_buffers: dict[QLocalSocket, bytearray] = {}
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_new_connection)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(debounce_ms)
        self._debounce_timer.timeout.connect(self._flush_batch)

    def start(self, initial_paths: Sequence[Path]) -> bool:
        """Start listening on the per-user pipe and queue any initial paths."""
        QLocalServer.removeServer(self._pipe_name)
        if not self._server.listen(self._pipe_name):
            self._logger.warning("Failed to listen on IPC pipe %s", self._pipe_name)
            return False
        if initial_paths:
            self._enqueue_paths(initial_paths)
        return True

    def stop(self) -> None:
        """Stop the pipe server cleanly."""
        self._debounce_timer.stop()
        self._client_buffers.clear()
        self._server.close()

    def _enqueue_paths(self, paths: Sequence[Path]) -> None:
        self._pending_paths.extend(paths)
        self._debounce_timer.start()

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            self._client_buffers[socket] = bytearray()
            socket.readyRead.connect(lambda sock=socket: self._drain_client(sock))
            socket.disconnected.connect(lambda sock=socket: self._finalize_client(sock))
            self._drain_client(socket)

    def _drain_client(self, socket: QLocalSocket) -> None:
        buf = self._client_buffers.get(socket)
        if buf is None or not socket.isOpen():
            return
        if socket.bytesAvailable() > 0:
            buf.extend(bytes(socket.readAll()))
        self._consume_complete_lines(buf)

    def _finalize_client(self, socket: QLocalSocket) -> None:
        buf = self._client_buffers.pop(socket, None)
        if buf is not None:
            if socket.isOpen() and socket.bytesAvailable() > 0:
                buf.extend(bytes(socket.readAll()))
            self._consume_complete_lines(buf, flush_remainder=True)
        socket.deleteLater()

    def _consume_complete_lines(self, buf: bytearray, *, flush_remainder: bool = False) -> None:
        while b"\n" in buf:
            idx = buf.index(b"\n")
            raw_line = bytes(buf[:idx])
            del buf[: idx + 1]
            self._process_frame(raw_line)
        if flush_remainder and buf:
            raw_line = bytes(buf)
            buf.clear()
            self._process_frame(raw_line)

    def _process_frame(self, raw_line: bytes) -> None:
        text = raw_line.decode("utf-8", errors="replace").strip()
        if not text:
            return
        try:
            paths = decode_ipc_line(text)
        except json.JSONDecodeError:
            self._logger.warning("Ignored malformed IPC payload.")
            return
        if paths:
            self._enqueue_paths(paths)

    def _flush_batch(self) -> None:
        if self._server.hasPendingConnections():
            self._on_new_connection()
            if self._debounce_timer.isActive():
                return
        if not self._pending_paths:
            return
        batch = list(self._pending_paths)
        self._pending_paths.clear()
        self.batch_ready.emit(batch)
