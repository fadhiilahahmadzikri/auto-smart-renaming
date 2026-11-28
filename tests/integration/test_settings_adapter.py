"""Integration tests for layered TOML settings, env/CLI overrides, and presets."""

from __future__ import annotations

from typing import TYPE_CHECKING

from autosmartrename.adapters.settings import TomlSettingsAdapter
from autosmartrename.core.enums import OrderBy, ThemeMode
from autosmartrename.core.models import RenameOptions, UiOptions
from autosmartrename.errors import ErrorCode

if TYPE_CHECKING:
    from pathlib import Path


def test_settings_layering_and_persistence(tmp_path: Path) -> None:
    user_toml = tmp_path / "settings.toml"
    user_toml.write_text('[naming]\nseparator = "-"\n[ui]\ntheme = "light"\n', encoding="utf-8")

    adapter = TomlSettingsAdapter(
        user_toml,
        environ={"ASR_NAMING__PREFIX": "envprefix"},
        cli_overrides={"naming": {"order_by": OrderBy.MTIME.value}, "ui": {"theme": "dark"}},
    )
    policy, warnings = adapter.load_policy()
    assert warnings == ()
    assert policy.naming.separator == "-"
    assert policy.naming.prefix == "envprefix"
    assert policy.naming.order_by == OrderBy.MTIME
    assert policy.ui.theme == ThemeMode.DARK

    adapter.save_naming_options(RenameOptions(prefix="saved", suffix="v1"))
    adapter.save_ui_options(
        UiOptions(theme=ThemeMode.LIGHT, remember_last_rules=False, check_updates_on_startup=False)
    )
    adapter.save_preset("screenshots", RenameOptions(prefix="shot"))
    reloaded, _ = TomlSettingsAdapter(user_toml).load_policy()
    assert reloaded.naming.prefix == "saved"
    assert reloaded.ui.check_updates_on_startup is False
    assert reloaded.ui.remember_last_rules is False
    assert reloaded.presets["screenshots"].prefix == "shot"

    adapter.delete_preset("screenshots")
    after_del, _ = TomlSettingsAdapter(user_toml).load_policy()
    assert "screenshots" not in after_del.presets


def test_invalid_user_toml_falls_back_gracefully(tmp_path: Path) -> None:
    broken = tmp_path / "settings.toml"
    broken.write_text("[naming\nbad = ???", encoding="utf-8")

    policy, warnings = TomlSettingsAdapter(broken).load_policy()
    assert ErrorCode.CONFIG_INVALID_TOML.value in warnings
    assert policy.naming.separator == "_"
