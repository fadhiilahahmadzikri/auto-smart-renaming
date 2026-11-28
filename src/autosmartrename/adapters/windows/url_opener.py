"""Windows desktop URL opener implementing UrlOpenerPort safely."""

from __future__ import annotations

import logging
import os
import sys
from urllib.parse import urlsplit

_ALLOWED_URL_SCHEMES = frozenset({"http", "https"})


class WindowsUrlOpener:
    """Open validated HTTP/HTTPS URLs using the Windows shell association."""

    def __init__(self, *, logger: logging.Logger | None = None) -> None:
        self._logger = logger or logging.getLogger(__name__)

    def open_url(self, url: str) -> bool:
        """Validate URL scheme and launch it in the default desktop browser."""
        parsed = urlsplit(url.strip())
        if parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES or not parsed.netloc:
            self._logger.warning("Rejected non-HTTP(S) URL launch: %s", url)
            return False

        if sys.platform != "win32":
            return False

        try:
            os.startfile(url.strip())
        except OSError:
            self._logger.warning("Failed to open browser URL: %s", url, exc_info=True)
            return False
        return True
