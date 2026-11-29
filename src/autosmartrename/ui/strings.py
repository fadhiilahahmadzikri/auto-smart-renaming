"""Centralized UI strings and failure-to-text formatting helpers (i18n-ready)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QCoreApplication

from autosmartrename.core.enums import (
    CaseStyle,
    ContextPlacement,
    CounterPosition,
    Direction,
    ExtensionMode,
    MissingContextPolicy,
    OrderBy,
    PlanStatus,
    SlugStyle,
)
from autosmartrename.ui._error_messages import (
    format_config_warning_message,
    format_error_message,
    format_issue_message,
    format_warning_message,
)

if TYPE_CHECKING:
    from autosmartrename.core.models import Issue, PlanWarning
    from autosmartrename.errors import AsrError


def _tr(text: str) -> str:
    return QCoreApplication.translate("AutoSmartRenaming", text)


class UiStrings:
    """Named UI string accessors keeping presentation copy out of domain/data layers."""

    @staticmethod
    def app_title() -> str:
        return _tr("Auto Smart Renaming")

    @staticmethod
    def files_selected(count: int) -> str:
        noun = _tr("file") if count == 1 else _tr("files")
        return f"{count} {noun} " + _tr("selected")

    @staticmethod
    def add_files_button() -> str:
        return _tr("Add files...")

    @staticmethod
    def clear_files_button() -> str:
        return _tr("Clear files")

    @staticmethod
    def options_button() -> str:
        return _tr("Options")

    @staticmethod
    def github_button() -> str:
        return _tr("Open GitHub repository")

    @staticmethod
    def author_credit() -> str:
        return _tr("by Fadhiilah Ahmad Zikri")

    @staticmethod
    def updates_section_title() -> str:
        return _tr("Updates")

    @staticmethod
    def check_updates_startup_label() -> str:
        return _tr("Check for updates on startup")

    @staticmethod
    def check_updates_now_button() -> str:
        return _tr("Check now")

    @staticmethod
    def checking_updates_status() -> str:
        return _tr("Checking for updates...")

    @staticmethod
    def up_to_date_status(version: str) -> str:
        return _tr("Up to date") + f" (v{version})"

    @staticmethod
    def update_available_status(version: str) -> str:
        return _tr("Update available") + f": v{version}"

    @staticmethod
    def update_available_toast(version: str) -> str:
        return _tr("Version") + f" v{version} " + _tr("is available.")

    @staticmethod
    def install_update_button() -> str:
        return _tr("Install update")

    @staticmethod
    def downloading_update_toast(version: str) -> str:
        return _tr("Downloading") + f" v{version}..."

    @staticmethod
    def options_dialog_title() -> str:
        return _tr("Advanced Options & Presets")

    @staticmethod
    def formatting_section_title() -> str:
        return _tr("Formatting & Ordering")

    @staticmethod
    def done_button() -> str:
        return _tr("Done")

    @staticmethod
    def prefix_label() -> str:
        return _tr("Prefix")

    @staticmethod
    def prefix_placeholder() -> str:
        return _tr("e.g. screenshot")

    @staticmethod
    def suffix_label() -> str:
        return _tr("Suffix")

    @staticmethod
    def suffix_placeholder() -> str:
        return _tr("e.g. v2")

    @staticmethod
    def counter_label() -> str:
        return _tr("Counter")

    @staticmethod
    def counter_off() -> str:
        return _tr("Off")

    @staticmethod
    def counter_increment() -> str:
        return _tr("Increment")

    @staticmethod
    def counter_decrement() -> str:
        return _tr("Decrement")

    @staticmethod
    def counter_start() -> str:
        return _tr("Start")

    @staticmethod
    def counter_step() -> str:
        return _tr("Step")

    @staticmethod
    def counter_width() -> str:
        return _tr("Width")

    @staticmethod
    def more_options_collapsed() -> str:
        return _tr("+ More options")

    @staticmethod
    def more_options_expanded() -> str:
        return _tr("- More options")

    @staticmethod
    def order_label() -> str:
        return _tr("Order")

    @staticmethod
    def separator_label() -> str:
        return _tr("Separator")

    @staticmethod
    def case_label() -> str:
        return _tr("Case")

    @staticmethod
    def extension_label() -> str:
        return _tr("Extension")

    @staticmethod
    def counter_position_label() -> str:
        return _tr("Counter position")

    @staticmethod
    def keep_stem_label() -> str:
        return _tr("Keep original stem")

    @staticmethod
    def preset_label() -> str:
        return _tr("Preset")

    @staticmethod
    def preset_none() -> str:
        return _tr("(Custom)")

    @staticmethod
    def preset_save_button() -> str:
        return _tr("Save preset...")

    @staticmethod
    def preset_delete_button() -> str:
        return _tr("Delete")

    @staticmethod
    def preset_prompt_title() -> str:
        return _tr("Save Preset")

    @staticmethod
    def preset_prompt_label() -> str:
        return _tr("Preset name:")

    @staticmethod
    def context_prompt_question() -> str:
        return _tr("Need custom per-file semantic names from a JSON file?")

    @staticmethod
    def add_context_button() -> str:
        return _tr("Add JSON context")

    @staticmethod
    def hide_context_tooltip() -> str:
        return _tr("Hide context panel")

    @staticmethod
    def context_drop_subhint() -> str:
        return _tr("Use Browse or Generate template below (opens automatically in your editor)")

    @staticmethod
    def context_drop_hint() -> str:
        return _tr("Drop context.json here")

    @staticmethod
    def context_loaded(filename: str, count: int, mode: str) -> str:
        return f"{filename} ({mode}, {count} " + _tr("entries") + ")"

    @staticmethod
    def browse_button() -> str:
        return _tr("Browse...")

    @staticmethod
    def generate_template_button() -> str:
        return _tr("Generate template")

    @staticmethod
    def clear_context_button() -> str:
        return _tr("Clear")

    @staticmethod
    def sync_context_button() -> str:
        return _tr("Sync")

    @staticmethod
    def sync_context_tooltip() -> str:
        return _tr("Reload the active JSON file from disk (F5)")

    @staticmethod
    def open_json_button() -> str:
        return _tr("Edit JSON")

    @staticmethod
    def open_json_tooltip() -> str:
        return _tr("Open active JSON file in external editor")

    @staticmethod
    def template_sync_hint(filename: str) -> str:
        return f"{filename} — " + _tr("edit and save in your editor, auto-syncs or click Sync")

    @staticmethod
    def context_synced_toast(filename: str) -> str:
        return _tr("Synced") + f" {filename}."

    @staticmethod
    def context_nothing_to_sync() -> str:
        return _tr("No active JSON context file to sync.")

    @staticmethod
    def manual_edit_tooltip() -> str:
        return _tr("Manually edited (double-click, click pencil, or clear to revert)")

    @staticmethod
    def editable_cell_tooltip() -> str:
        return _tr("Double-click or click pencil to edit filename directly")

    @staticmethod
    def edit_name_action() -> str:
        return _tr("Edit name...")

    @staticmethod
    def revert_manual_edit_action() -> str:
        return _tr("Revert to automatic name")

    @staticmethod
    def reset_manual_edits_button(count: int) -> str:
        return _tr("Reset edits") + f" ({count})"

    @staticmethod
    def place_context_label() -> str:
        return _tr("Place context")

    @staticmethod
    def context_style_label() -> str:
        return _tr("Context style")

    @staticmethod
    def missing_context_label() -> str:
        return _tr("If missing")

    @staticmethod
    def preview_heading() -> str:
        return _tr("Preview (dry run)")

    @staticmethod
    def col_original() -> str:
        return _tr("Original")

    @staticmethod
    def col_new_name() -> str:
        return _tr("New name")

    @staticmethod
    def col_state() -> str:
        return _tr("State")

    @staticmethod
    def undo_last_button() -> str:
        return _tr("Undo last")

    @staticmethod
    def undo_action_button() -> str:
        return _tr("Undo")

    @staticmethod
    def cancel_button() -> str:
        return _tr("Cancel")

    @staticmethod
    def rename_button(count: int) -> str:
        return f"{_tr('Rename')} {count}" if count > 0 else _tr("Rename")

    @staticmethod
    def renamed_toast(count: int) -> str:
        noun = _tr("file") if count == 1 else _tr("files")
        return f"{_tr('Renamed')} {count} {noun}."

    @staticmethod
    def partial_toast(applied: int, failed: int) -> str:
        return f"{_tr('Renamed')} {applied}; {failed} {_tr('failed')}."

    @staticmethod
    def undone_toast(count: int) -> str:
        noun = _tr("file") if count == 1 else _tr("files")
        return f"{_tr('Restored')} {count} {noun}."

    @staticmethod
    def template_saved_toast(path_text: str) -> str:
        return f"{_tr('Saved template:')} {path_text}"

    @staticmethod
    def template_saved_and_opened_toast(path_text: str, editor_name: str) -> str:
        return f"{_tr('Opened in')} {editor_name}: {path_text}"

    @staticmethod
    def folders_skipped_warning() -> str:
        return _tr("Folders were skipped (v1 supports files only).")

    @staticmethod
    def order_label_for(value: OrderBy) -> str:
        mapping = {
            OrderBy.NATURAL_NAME: _tr("Natural name"),
            OrderBy.MTIME: _tr("Modified time"),
            OrderBy.CTIME: _tr("Created time"),
        }
        return mapping[value]

    @staticmethod
    def case_label_for(value: CaseStyle) -> str:
        mapping = {
            CaseStyle.PRESERVE: _tr("Preserve"),
            CaseStyle.LOWER: _tr("lowercase"),
            CaseStyle.UPPER: _tr("UPPERCASE"),
        }
        return mapping[value]

    @staticmethod
    def extension_label_for(value: ExtensionMode) -> str:
        mapping = {
            ExtensionMode.LAST: _tr("Last (.gz)"),
            ExtensionMode.ALL: _tr("All (.tar.gz)"),
        }
        return mapping[value]

    @staticmethod
    def counter_pos_label_for(value: CounterPosition) -> str:
        mapping = {
            CounterPosition.AFTER_STEM: _tr("After stem"),
            CounterPosition.BEFORE_STEM: _tr("Before stem"),
        }
        return mapping[value]

    @staticmethod
    def placement_label_for(value: ContextPlacement) -> str:
        mapping = {
            ContextPlacement.END: _tr("End"),
            ContextPlacement.AFTER_PREFIX: _tr("After prefix"),
            ContextPlacement.BEFORE_SUFFIX: _tr("Before suffix"),
        }
        return mapping[value]

    @staticmethod
    def slug_label_for(value: SlugStyle) -> str:
        mapping = {
            SlugStyle.SNAKE: _tr("snake_case"),
            SlugStyle.KEBAB: _tr("kebab-case"),
            SlugStyle.PRESERVE: _tr("Preserve"),
        }
        return mapping[value]

    @staticmethod
    def missing_policy_label_for(value: MissingContextPolicy) -> str:
        mapping = {
            MissingContextPolicy.WARN: _tr("Warn"),
            MissingContextPolicy.SKIP: _tr("Skip row"),
            MissingContextPolicy.BLOCK: _tr("Block apply"),
        }
        return mapping[value]

    @staticmethod
    def direction_for(value: Direction) -> str:
        return _tr("Increment") if value == Direction.INCREMENT else _tr("Decrement")

    @staticmethod
    def plan_status_label(status: PlanStatus) -> str:
        mapping = {
            PlanStatus.OK: _tr("OK"),
            PlanStatus.UNCHANGED: _tr("Unchanged"),
            PlanStatus.CONFLICT: _tr("Conflict"),
            PlanStatus.INVALID: _tr("Invalid"),
            PlanStatus.MISSING_CONTEXT: _tr("Missing context"),
        }
        return mapping[status]

    @staticmethod
    def format_issue(issue: Issue) -> str:
        return format_issue_message(issue)

    @staticmethod
    def format_warning(warning: PlanWarning) -> str:
        return format_warning_message(warning)

    @staticmethod
    def format_error(exc: AsrError) -> str:
        return format_error_message(exc)

    @staticmethod
    def format_config_warning(code_value: str) -> str:
        return format_config_warning_message(code_value)
