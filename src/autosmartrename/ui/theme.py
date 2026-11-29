"""Design tokens and QSS stylesheet generator supporting light, dark, and system themes."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPalette

from autosmartrename.core.enums import PlanStatus, ThemeMode


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    """Immutable UI design token palette."""

    is_dark: bool
    background: str
    surface: str
    surface_alt: str
    border: str
    text_primary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    status_ok: str
    status_unchanged: str
    status_conflict: str
    status_invalid: str
    status_warning: str
    toast_bg: str
    toast_border: str
    radius_px: int = 6
    space_xs: int = 4
    space_sm: int = 8
    space_md: int = 12
    space_lg: int = 16


LIGHT_TOKENS = ThemeTokens(
    is_dark=False,
    background="#F7F8FA",
    surface="#FFFFFF",
    surface_alt="#F0F2F5",
    border="#D0D5DD",
    text_primary="#101828",
    text_muted="#667085",
    accent="#155EEF",
    accent_hover="#124EC9",
    accent_text="#FFFFFF",
    status_ok="#067647",
    status_unchanged="#667085",
    status_conflict="#B42318",
    status_invalid="#B42318",
    status_warning="#B54708",
    toast_bg="#EFF4FF",
    toast_border="#B2DDFF",
)

DARK_TOKENS = ThemeTokens(
    is_dark=True,
    background="#14171C",
    surface="#1C2027",
    surface_alt="#252A33",
    border="#343B47",
    text_primary="#F2F4F7",
    text_muted="#98A2B3",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_text="#FFFFFF",
    status_ok="#32D583",
    status_unchanged="#98A2B3",
    status_conflict="#F97066",
    status_invalid="#F97066",
    status_warning="#FDB022",
    toast_bg="#1E293B",
    toast_border="#334155",
)


_DARK_PALETTE_LIGHTNESS_THRESHOLD = 128


def resolve_tokens(theme: ThemeMode) -> ThemeTokens:
    """Resolve effective light or dark design tokens from theme preference and system hint."""
    if theme == ThemeMode.DARK:
        return DARK_TOKENS
    if theme == ThemeMode.LIGHT:
        return LIGHT_TOKENS

    app: QCoreApplication | None = QGuiApplication.instance()
    if app is not None:
        hints = QGuiApplication.styleHints()
        if hints is not None:
            scheme = hints.colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return DARK_TOKENS
            if scheme == Qt.ColorScheme.Light:
                return LIGHT_TOKENS
        window_color = QGuiApplication.palette().color(QPalette.ColorRole.Window)
        if window_color.lightness() < _DARK_PALETTE_LIGHTNESS_THRESHOLD:
            return DARK_TOKENS
    return LIGHT_TOKENS


def status_foreground_color(status: PlanStatus, tokens: ThemeTokens) -> QColor:
    """Map PlanStatus to the configured semantic color token."""
    mapping = {
        PlanStatus.OK: tokens.status_ok,
        PlanStatus.UNCHANGED: tokens.status_unchanged,
        PlanStatus.CONFLICT: tokens.status_conflict,
        PlanStatus.INVALID: tokens.status_invalid,
        PlanStatus.MISSING_CONTEXT: tokens.status_warning,
    }
    return QColor(mapping[status])


def build_stylesheet(tokens: ThemeTokens) -> str:
    """Generate clean QSS from centralized design tokens."""
    return f"""
    QWidget {{
        background-color: transparent;
        color: {tokens.text_primary};
        font-size: 13px;
    }}
    QMainWindow, QDialog {{
        background-color: {tokens.background};
        color: {tokens.text_primary};
        font-size: 13px;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        background-color: {tokens.surface};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
        padding: 5px 8px;
        min-height: 20px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {tokens.surface};
        color: {tokens.text_primary};
        border: 1px solid {tokens.border};
        selection-background-color: {tokens.accent};
        selection-color: {tokens.accent_text};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border-color: {tokens.accent};
    }}
    QLineEdit#inlineRenameEditor {{
        background-color: {tokens.surface};
        color: {tokens.text_primary};
        border: 1.5px solid {tokens.accent};
        border-radius: 4px;
        padding: 1px 6px;
        min-height: 16px;
    }}
    QRadioButton {{
        spacing: 6px;
    }}
    QRadioButton::indicator {{
        width: 14px;
        height: 14px;
        border-radius: 8px;
        border: 1.5px solid {tokens.text_muted};
        background-color: {tokens.surface};
    }}
    QRadioButton::indicator:hover {{
        border-color: {tokens.accent};
    }}
    QRadioButton::indicator:checked {{
        width: 10px;
        height: 10px;
        border-radius: 9px;
        border: 4px solid {tokens.accent};
        background-color: {tokens.accent_text};
    }}
    QFrame#numberStepper {{
        background-color: {tokens.surface};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
    }}
    QFrame#numberStepper[focused="true"] {{
        border-color: {tokens.accent};
    }}
    QSpinBox#stepperInput {{
        background-color: transparent;
        border: none;
        border-radius: 0px;
        padding: 2px 2px;
        min-height: 20px;
    }}
    QPushButton#stepperBtn {{
        background-color: transparent;
        border: none;
        border-radius: 4px;
        padding: 0px;
        min-width: 0px;
        min-height: 0px;
    }}
    QPushButton#stepperBtn:hover:enabled {{
        background-color: {tokens.surface_alt};
    }}
    QPushButton#stepperBtn:pressed:enabled {{
        background-color: {tokens.border};
    }}
    QPushButton#stepperBtn:disabled {{
        background-color: transparent;
    }}
    QPushButton {{
        background-color: {tokens.surface};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
        padding: 6px 12px;
    }}
    QPushButton:hover {{
        background-color: {tokens.surface_alt};
    }}
    QPushButton[iconBtn="true"] {{
        padding: 4px;
        min-width: 24px;
        min-height: 24px;
    }}
    QPushButton[dangerBtn="true"] {{
        color: {tokens.status_invalid};
        border-color: {tokens.border};
    }}
    QPushButton[dangerBtn="true"]:hover {{
        background-color: {tokens.surface_alt};
        border-color: {tokens.status_invalid};
    }}
    QPushButton[primary="true"] {{
        background-color: {tokens.accent};
        border-color: {tokens.accent};
        color: {tokens.accent_text};
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{
        background-color: {tokens.accent_hover};
    }}
    QPushButton:disabled {{
        color: {tokens.text_muted};
        background-color: {tokens.surface_alt};
        border-color: {tokens.border};
    }}
    QTableView {{
        background-color: {tokens.surface};
        alternate-background-color: {tokens.surface_alt};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
        gridline-color: {tokens.border};
    }}
    QHeaderView::section {{
        background-color: {tokens.surface_alt};
        color: {tokens.text_primary};
        border: none;
        border-bottom: 1px solid {tokens.border};
        padding: 6px 8px;
        font-weight: 600;
    }}
    QFrame[panelCard="true"] {{
        background-color: {tokens.surface};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
    }}
    QFrame[contextPrompt="true"] {{
        background-color: {tokens.surface_alt};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
    }}
    QFrame[dropZone="true"] {{
        background-color: {tokens.background};
        border: 1px dashed {tokens.border};
        border-radius: {tokens.radius_px}px;
    }}
    QFrame[dropZone="true"][dragActive="true"] {{
        background-color: {tokens.toast_bg};
        border-color: {tokens.accent};
    }}
    QFrame[toastBanner="true"] {{
        background-color: {tokens.toast_bg};
        border: 1px solid {tokens.toast_border};
        border-radius: {tokens.radius_px}px;
    }}
    QLabel[heading="true"] {{
        font-size: 14px;
        font-weight: 600;
    }}
    QLabel[sectionTitle="true"] {{
        font-weight: 600;
    }}
    QLabel[pillBadge="true"] {{
        background-color: {tokens.surface_alt};
        border: 1px solid {tokens.border};
        border-radius: {tokens.radius_px}px;
        padding: 3px 8px;
        color: {tokens.text_muted};
    }}
    QLabel[muted="true"] {{
        color: {tokens.text_muted};
    }}
    QLabel#mutedAuthor {{
        color: {tokens.text_muted};
        font-size: 12px;
    }}
    QLabel[errorText="true"] {{
        color: {tokens.status_invalid};
    }}
    QLabel[warningText="true"] {{
        color: {tokens.status_warning};
    }}
    """
