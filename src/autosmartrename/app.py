"""Single composition root wiring configuration, adapters, services, IPC, and PyQt6 UI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO
from uuid import uuid4

from platformdirs import user_config_dir, user_data_dir

from autosmartrename.adapters.context_json import ContextJsonAdapter
from autosmartrename.adapters.filesystem import OsFileSystemAdapter
from autosmartrename.adapters.github_updater import GitHubReleaseAdapter
from autosmartrename.adapters.journal import JsonLinesJournalAdapter
from autosmartrename.adapters.settings import TomlSettingsAdapter
from autosmartrename.adapters.windows.rules import build_windows_filename_rules
from autosmartrename.adapters.windows.shell_registry import WindowsShellRegistryAdapter
from autosmartrename.config.constants import (
    GITHUB_REPO_URL,
    JOURNAL_DIR_NAME,
    JOURNAL_FILENAME,
    USER_SETTINGS_FILENAME,
)
from autosmartrename.core.enums import OrderBy, ThemeMode
from autosmartrename.errors import ShellIntegrationError
from autosmartrename.logging_setup import configure_logging
from autosmartrename.meta import AppIdentity, resolve_app_identity
from autosmartrename.services.context_service import ContextService
from autosmartrename.services.rename_service import RenameService
from autosmartrename.services.undo_service import UndoService
from autosmartrename.services.update_service import UpdateService

if TYPE_CHECKING:
    import logging
    from collections.abc import Sequence
    from types import TracebackType

    from PyQt6.QtCore import QCoreApplication

_EXIT_OK = 0
_EXIT_ERROR = 1


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="asr",
        description="Auto Smart Renaming — deterministic bulk file renamer.",
    )
    parser.add_argument("paths", nargs="*", help="Files to load in the preview window.")
    parser.add_argument(
        "--from-shell",
        action="store_true",
        help="Launched from Windows Explorer shell verb (enables batch IPC coalescing).",
    )
    parser.add_argument(
        "--from-sendto",
        action="store_true",
        help="Launched from the Windows Send To menu.",
    )
    parser.add_argument(
        "--from-share",
        action="store_true",
        help="Launched from Windows Share target activation.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Verify packaged defaults, planner, Qt plugin, and IPC collector, then exit.",
    )
    parser.add_argument(
        "--paths-file",
        type=Path,
        default=None,
        help="Read newline-delimited UTF-8 file paths from disk.",
    )
    parser.add_argument(
        "--cleanup-paths-file",
        action="store_true",
        help="Delete the temporary --paths-file after ingesting its paths.",
    )
    parser.add_argument(
        "--context",
        type=Path,
        default=None,
        help="Optional JSON context file to load on startup.",
    )
    parser.add_argument(
        "--install-shell",
        action="store_true",
        help="Register per-user HKCU Explorer context-menu integration and exit.",
    )
    parser.add_argument(
        "--uninstall-shell",
        action="store_true",
        help="Remove per-user HKCU Explorer context-menu integration and exit.",
    )
    parser.add_argument(
        "--check-shell",
        action="store_true",
        help="Check whether per-user Explorer shell integration is installed and exit.",
    )
    parser.add_argument(
        "--theme",
        choices=[item.value for item in ThemeMode],
        default=None,
        help="Override UI theme for this session.",
    )
    parser.add_argument(
        "--separator",
        default=None,
        help="Override filename slot separator for this session.",
    )
    parser.add_argument(
        "--order-by",
        choices=[item.value for item in OrderBy],
        default=None,
        help="Override deterministic file order for this session.",
    )
    parser.add_argument(
        "--no-ipc",
        action="store_true",
        help="Disable single-instance pipe collector.",
    )
    return parser


def _write_stream(stream: TextIO | None, text: str) -> None:
    if stream is not None:
        stream.write(text)
        stream.flush()


def _build_cli_overrides(args: argparse.Namespace) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    naming: dict[str, Any] = {}
    if args.separator is not None:
        naming["separator"] = args.separator
    if args.order_by is not None:
        naming["order_by"] = args.order_by
    if naming:
        overrides["naming"] = naming
    if args.theme is not None:
        overrides["ui"] = {"theme": args.theme}
    return overrides


def _resolve_input_paths(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = [Path(raw) for raw in args.paths]
    if args.paths_file is not None and args.paths_file.exists():
        lines = args.paths_file.read_text(encoding="utf-8").splitlines()
        paths.extend(Path(line.strip()) for line in lines if line.strip())
        if getattr(args, "cleanup_paths_file", False):
            args.paths_file.unlink(missing_ok=True)
    return paths


def _handle_shell_commands(args: argparse.Namespace, logger: logging.Logger) -> int | None:
    if not (args.install_shell or args.uninstall_shell or args.check_shell):
        return None
    identity = resolve_app_identity()
    shell_adapter = WindowsShellRegistryAdapter(identity)
    try:
        if args.install_shell:
            shell_adapter.install(Path(sys.executable))
            msg = f"Installed shell menu for {identity.display_name}.\n"
            logger.info(msg.strip())
            _write_stream(sys.stdout, msg)
            return _EXIT_OK
        if args.uninstall_shell:
            shell_adapter.uninstall()
            msg = f"Removed shell menu for {identity.display_name}.\n"
            logger.info(msg.strip())
            _write_stream(sys.stdout, msg)
            return _EXIT_OK
        installed = shell_adapter.is_installed()
        status = "installed\n" if installed else "not-installed\n"
        _write_stream(sys.stdout, status)
        return _EXIT_OK
    except ShellIntegrationError as exc:
        logger.exception("Shell integration failed")
        _write_stream(sys.stderr, f"Shell integration error ({exc.code.value}): {exc}\n")
        return _EXIT_ERROR


def _install_exception_hook(identity: AppIdentity, logger: logging.Logger) -> None:
    def _handle_exception(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
        from PyQt6.QtWidgets import QApplication, QMessageBox

        if QApplication.instance() is not None:
            QMessageBox.critical(
                None,
                identity.display_name,
                f"An unexpected error occurred: {exc_value}\nDetails were written to the log.",
            )

    sys.excepthook = _handle_exception


def _run_self_test(identity: AppIdentity, logger: logging.Logger) -> int:
    try:
        import tempfile

        from PyQt6.QtWidgets import QApplication

        from autosmartrename.adapters.ipc import SingleInstanceCollector
        from autosmartrename.core.models import FileEntry, RenameOptions
        from autosmartrename.core.planner import plan as build_pure_plan
        from autosmartrename.ui.main_window import MainWindow
        from autosmartrename.ui.presenter import PresenterServices, RenamePresenter

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            settings_adapter = TomlSettingsAdapter(tmp_path / "nonexistent.toml")
            policy, warnings = settings_adapter.load_policy()
            if warnings:
                raise RuntimeError(f"Packaged defaults produced warnings: {warnings}")

            rules = build_windows_filename_rules(policy.safety)
            sample = Path("C:/selftest/IMG_001.png")
            planned = build_pure_plan(
                [FileEntry(path=sample)],
                RenameOptions(prefix="selftest"),
                None,
                {sample.parent: frozenset({sample.name.casefold()})},
                rules,
            )
            target = planned.items[0].target
            if not planned.is_applicable or target is None or target.name != "selftest_IMG_001.png":
                raise RuntimeError("Pure planner self-test check failed.")

            existing_app: QCoreApplication | None = QApplication.instance()
            qt_app = (
                existing_app
                if isinstance(existing_app, QApplication)
                else QApplication(sys.argv[:1])
            )
            fs_adapter = OsFileSystemAdapter()
            journal_adapter = JsonLinesJournalAdapter(tmp_path / "journal.jsonl")
            presenter = RenamePresenter(
                policy=policy,
                services=PresenterServices(
                    rename=RenameService(fs_adapter, journal_adapter, rules, policy.safety),
                    undo=UndoService(fs_adapter, journal_adapter, rules),
                    context=ContextService(ContextJsonAdapter(), fs_adapter),
                    settings=settings_adapter,
                ),
            )
            window = MainWindow(presenter, theme_mode=policy.ui.theme)
            window.close()

            pipe_name = f"{identity.app_id}-selftest-{uuid4().hex[:8]}"
            collector = SingleInstanceCollector(
                pipe_name,
                debounce_ms=policy.performance.ipc_batch_debounce_ms,
                logger=logger,
                parent=qt_app,
            )
            if not collector.start(()):
                raise RuntimeError("IPC collector failed to listen during self-test.")
            collector.stop()

        logger.info("Self-test passed cleanly.")
        return _EXIT_OK
    except Exception:
        logger.exception("Self-test failed")
        return _EXIT_ERROR


def run(argv: Sequence[str] | None = None) -> int:
    """Application entrypoint orchestrating CLI actions, self-test, or PyQt6 GUI."""
    import logging

    identity = resolve_app_identity()
    configure_logging(identity)
    logger = logging.getLogger(identity.app_id)

    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.self_test:
        return _run_self_test(identity, logger)

    shell_exit = _handle_shell_commands(args, logger)
    if shell_exit is not None:
        return shell_exit

    return _launch_gui(args, identity, logger)


def _launch_gui(
    args: argparse.Namespace,
    identity: AppIdentity,
    logger: logging.Logger,
) -> int:
    from PyQt6.QtWidgets import QApplication

    from autosmartrename.adapters.ipc import (
        SingleInstanceCollector,
        build_pipe_name,
        try_send_to_primary,
    )
    from autosmartrename.adapters.windows.editor import WindowsEditorOpener
    from autosmartrename.adapters.windows.share_target import extract_share_target_paths
    from autosmartrename.adapters.windows.url_opener import WindowsUrlOpener
    from autosmartrename.ui.main_window import MainWindow
    from autosmartrename.ui.presenter import PresenterServices, RenamePresenter
    from autosmartrename.ui.strings import UiStrings

    _install_exception_hook(identity, logger)

    initial_paths = _resolve_input_paths(args)
    shared_paths = extract_share_target_paths(logger)
    if shared_paths:
        initial_paths.extend(shared_paths)

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName(identity.display_name)
    qt_app.setApplicationVersion(identity.version)

    pipe_name = build_pipe_name(identity)
    if not args.no_ipc and try_send_to_primary(pipe_name, initial_paths):
        return _EXIT_OK

    config_dir = Path(user_config_dir(appname=identity.app_key, appauthor=False, roaming=True))
    data_dir = Path(user_data_dir(appname=identity.app_key, appauthor=False))
    settings_adapter = TomlSettingsAdapter(
        config_dir / USER_SETTINGS_FILENAME,
        cli_overrides=_build_cli_overrides(args),
    )
    policy, config_warnings = settings_adapter.load_policy()

    fs_adapter = OsFileSystemAdapter(
        allow_long_paths=policy.safety.allow_long_paths,
        max_path_length=policy.safety.max_path_length,
    )
    journal_adapter = JsonLinesJournalAdapter(
        data_dir / JOURNAL_DIR_NAME / JOURNAL_FILENAME,
        max_batches=policy.safety.undo_history,
    )
    context_adapter = ContextJsonAdapter()
    rules = build_windows_filename_rules(policy.safety)

    rename_service = RenameService(fs_adapter, journal_adapter, rules, policy.safety, logger=logger)
    undo_service = UndoService(fs_adapter, journal_adapter, rules, logger=logger)
    context_service = ContextService(context_adapter, fs_adapter)
    update_service = UpdateService(
        GitHubReleaseAdapter(logger=logger),
        data_dir / "updates",
        logger=logger,
    )

    presenter = RenamePresenter(
        policy=policy,
        services=PresenterServices(
            rename=rename_service,
            undo=undo_service,
            context=context_service,
            settings=settings_adapter,
            editor=WindowsEditorOpener(),
            updater=update_service,
            url_opener=WindowsUrlOpener(logger=logger),
            repo_url=GITHUB_REPO_URL,
            app_version=identity.version,
        ),
    )
    window = MainWindow(presenter, theme_mode=policy.ui.theme)

    collector: SingleInstanceCollector | None = None
    if not args.no_ipc:
        collector = SingleInstanceCollector(
            pipe_name,
            debounce_ms=policy.performance.ipc_batch_debounce_ms,
            logger=logger,
            parent=qt_app,
        )
        collector.batch_ready.connect(window.accept_shell_batch)

    if args.from_shell and collector is not None:
        presenter.initialize((), context_path=args.context)
        if not collector.start(initial_paths):
            presenter.set_files(initial_paths)
            window.show()
    else:
        if collector is not None:
            collector.start(())
        presenter.initialize(initial_paths, context_path=args.context)
        window.show()

    if config_warnings:
        window.show_notice(UiStrings.format_config_warning(config_warnings[0]))

    presenter.schedule_startup_update_check()
    return qt_app.exec()
