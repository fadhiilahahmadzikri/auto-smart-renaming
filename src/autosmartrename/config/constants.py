"""Centralized non-policy constants across config, IPC, schemas, and filenames."""

from __future__ import annotations

ENV_PREFIX = "ASR_"
ENV_NESTED_DELIMITER = "__"

DEFAULTS_RESOURCE_PACKAGE = "autosmartrename.config"
DEFAULTS_FILENAME = "defaults.toml"
USER_SETTINGS_FILENAME = "settings.toml"
JOURNAL_DIR_NAME = "journal"
JOURNAL_FILENAME = "journal.jsonl"
LOG_FILENAME = "autosmartrename.log"

LOG_MAX_BYTES = 1_048_576
LOG_BACKUP_COUNT = 3

IPC_PROTOCOL_VERSION = 1
IPC_CONNECT_TIMEOUT_MS = 150
IPC_WRITE_TIMEOUT_MS = 300
IPC_READ_CHUNK_WAIT_MS = 50

CONTEXT_SCHEMA_VERSION = 1
CONTEXT_SCHEMA_REF = "./context.schema.json"
CONTEXT_TEMPLATE_FILENAME = "context.json"

WINDOWS_CMD_MAX_CHARS = 32_767
TEMP_STEP_TOKEN_LEN = 12

GITHUB_OWNER = "fadhiilahahmadzikri"
GITHUB_REPO = "auto-smart-renaming"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_LATEST_RELEASE_API_URL = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)
GITHUB_ALLOWED_HOSTS = frozenset(
    {
        "api.github.com",
        "github.com",
    }
)
GITHUB_ALLOWED_HOST_SUFFIXES = (".githubusercontent.com",)
INSTALLER_ASSET_PREFIX = "AutoSmartRenaming-Setup-"
INSTALLER_ASSET_EXTENSION = ".exe"
INSTALLER_CHECKSUM_EXTENSION = ".sha256"
UPDATE_USER_AGENT = "AutoSmartRenaming-Updater"
UPDATE_API_TIMEOUT_SECONDS = 5
UPDATE_DOWNLOAD_TIMEOUT_SECONDS = 60
