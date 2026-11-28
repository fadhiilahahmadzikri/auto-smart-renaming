"""Layered TOML configuration loader and writer."""

from __future__ import annotations

import importlib.resources
import os
import tomllib
from typing import TYPE_CHECKING, Any

import tomli_w
from pydantic import ValidationError

from autosmartrename.config.constants import (
    DEFAULTS_FILENAME,
    DEFAULTS_RESOURCE_PACKAGE,
    ENV_NESTED_DELIMITER,
    ENV_PREFIX,
)
from autosmartrename.config.schema import (
    AppSettingsModel,
    naming_from_domain,
    to_domain_policy,
)
from autosmartrename.errors import ConfigError, ErrorCode

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from autosmartrename.core.models import AppPolicy, RenameOptions, UiOptions


def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _coerce_env_value(raw: str) -> bool | int | str:
    lowered = raw.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    try:
        return int(raw)
    except ValueError:
        return raw


def _collect_env_overrides(environ: Mapping[str, str]) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    for env_key, env_value in environ.items():
        if not env_key.startswith(ENV_PREFIX):
            continue
        remainder = env_key[len(ENV_PREFIX) :].lower()
        parts = [part for part in remainder.split(ENV_NESTED_DELIMITER) if part]
        if not parts:
            continue
        cursor = overrides
        for part in parts[:-1]:
            nested = cursor.setdefault(part, {})
            if not isinstance(nested, dict):
                break
            cursor = nested
        else:
            cursor[parts[-1]] = _coerce_env_value(env_value)
    return overrides


class TomlSettingsAdapter:
    """Loads defaults.toml -> user settings.toml -> ASR_* env -> CLI overrides."""

    def __init__(
        self,
        user_settings_path: Path,
        *,
        cli_overrides: Mapping[str, Any] | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._user_path = user_settings_path
        self._cli_overrides = dict(cli_overrides) if cli_overrides is not None else {}
        self._environ = environ if environ is not None else os.environ

    def load_policy(self) -> tuple[AppPolicy, tuple[str, ...]]:
        """Load effective policy, falling back cleanly to packaged defaults on invalid TOML."""
        warnings: list[str] = []
        defaults_dict = self._load_packaged_defaults()
        user_dict, user_warning = self._load_user_dict()
        if user_warning is not None:
            warnings.append(user_warning)

        env_dict = _collect_env_overrides(self._environ)
        merged = _deep_merge(defaults_dict, user_dict)
        merged = _deep_merge(merged, env_dict)
        merged = _deep_merge(merged, self._cli_overrides)

        try:
            validated = AppSettingsModel.model_validate(merged)
        except ValidationError:
            warnings.append(ErrorCode.CONFIG_VALIDATION_FAILED.value)
            fallback_merged = _deep_merge(defaults_dict, env_dict)
            fallback_merged = _deep_merge(fallback_merged, self._cli_overrides)
            try:
                validated = AppSettingsModel.model_validate(fallback_merged)
            except ValidationError:
                validated = AppSettingsModel.model_validate(defaults_dict)

        return (to_domain_policy(validated), tuple(warnings))

    def save_naming_options(self, options: RenameOptions) -> None:
        """Persist updated naming rules into the user TOML settings file."""
        raw = self._read_user_dict_for_write()
        raw["naming"] = naming_from_domain(options).model_dump(mode="json")
        self._write_user_dict(raw)

    def save_ui_options(self, options: UiOptions) -> None:
        """Persist updated UI preferences into the user TOML settings file."""
        raw = self._read_user_dict_for_write()
        ui_section = raw.setdefault("ui", {})
        if not isinstance(ui_section, dict):
            ui_section = {}
            raw["ui"] = ui_section
        ui_section["theme"] = options.theme.value
        ui_section["remember_last_rules"] = options.remember_last_rules
        ui_section["check_updates_on_startup"] = options.check_updates_on_startup
        self._write_user_dict(raw)

    def save_preset(self, name: str, options: RenameOptions) -> None:
        """Save or update a named preset in user settings."""
        clean_name = name.strip()
        if not clean_name:
            raise ConfigError(ErrorCode.CONFIG_SAVE_FAILED, "Preset name cannot be empty.")
        raw = self._read_user_dict_for_write()
        presets = raw.setdefault("presets", {})
        if not isinstance(presets, dict):
            presets = {}
            raw["presets"] = presets
        presets[clean_name] = naming_from_domain(options).model_dump(mode="json")
        self._write_user_dict(raw)

    def delete_preset(self, name: str) -> None:
        """Delete a named preset from user settings if present."""
        raw = self._read_user_dict_for_write()
        presets = raw.get("presets")
        if isinstance(presets, dict) and name in presets:
            del presets[name]
            self._write_user_dict(raw)

    @staticmethod
    def _load_packaged_defaults() -> dict[str, Any]:
        resource = importlib.resources.files(DEFAULTS_RESOURCE_PACKAGE).joinpath(DEFAULTS_FILENAME)
        content = resource.read_text(encoding="utf-8")
        return tomllib.loads(content)

    def _load_user_dict(self) -> tuple[dict[str, Any], str | None]:
        if not self._user_path.exists():
            return ({}, None)
        try:
            content = self._user_path.read_text(encoding="utf-8")
            parsed = tomllib.loads(content)
            return (parsed, None)
        except (OSError, tomllib.TOMLDecodeError):
            return ({}, ErrorCode.CONFIG_INVALID_TOML.value)

    def _read_user_dict_for_write(self) -> dict[str, Any]:
        data, _ = self._load_user_dict()
        return data

    def _write_user_dict(self, data: Mapping[str, Any]) -> None:
        try:
            self._user_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = tomli_w.dumps(dict(data))
            tmp_path = self._user_path.with_suffix(".toml.tmp")
            tmp_path.write_text(serialized, encoding="utf-8")
            tmp_path.replace(self._user_path)
        except OSError as exc:
            raise ConfigError(
                ErrorCode.CONFIG_SAVE_FAILED,
                str(exc),
                details={"path": str(self._user_path)},
            ) from exc
