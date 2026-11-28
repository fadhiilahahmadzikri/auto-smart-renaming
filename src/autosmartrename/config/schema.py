"""Pydantic v2 configuration schema and domain policy mapping."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from autosmartrename.core.enums import (
    CaseStyle,
    ContextPlacement,
    CounterPosition,
    Direction,
    ExtensionMode,
    MissingContextPolicy,
    OnErrorPolicy,
    OrderBy,
    SlugStyle,
    ThemeMode,
)
from autosmartrename.core.models import (
    AppPolicy,
    ContextOptions,
    CounterOptions,
    PerformanceOptions,
    RenameOptions,
    SafetyOptions,
    UiOptions,
)


class CounterConfigModel(BaseModel):
    """Validated counter section."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    direction: Direction = Direction.INCREMENT
    start: int = 1
    step: int = Field(default=1, ge=1)
    width: int = Field(default=3, ge=1, le=12)
    position: CounterPosition = CounterPosition.AFTER_STEM
    allow_negative: bool = False


class ContextConfigModel(BaseModel):
    """Validated context section."""

    model_config = ConfigDict(extra="forbid")

    placement: ContextPlacement = ContextPlacement.END
    slug_style: SlugStyle = SlugStyle.SNAKE
    on_missing: MissingContextPolicy = MissingContextPolicy.WARN


class NamingConfigModel(BaseModel):
    """Validated naming rule section."""

    model_config = ConfigDict(extra="forbid")

    prefix: str = ""
    suffix: str = ""
    separator: str = "_"
    case_style: CaseStyle = CaseStyle.PRESERVE
    keep_original_stem: bool = True
    order_by: OrderBy = OrderBy.NATURAL_NAME
    extension_mode: ExtensionMode = ExtensionMode.LAST
    counter: CounterConfigModel = Field(default_factory=CounterConfigModel)
    context: ContextConfigModel = Field(default_factory=ContextConfigModel)


class SafetyConfigModel(BaseModel):
    """Validated safety policy section."""

    model_config = ConfigDict(extra="forbid")

    allow_overwrite: bool = False
    on_error: OnErrorPolicy = OnErrorPolicy.ROLLBACK
    max_path_length: int = Field(default=259, ge=32, le=32767)
    allow_long_paths: bool = False
    undo_history: int = Field(default=20, ge=1, le=500)


class PerformanceConfigModel(BaseModel):
    """Validated performance and debounce section."""

    model_config = ConfigDict(extra="forbid")

    async_threshold: int = Field(default=2000, ge=1)
    preview_debounce_ms: int = Field(default=150, ge=0, le=5000)
    ipc_batch_debounce_ms: int = Field(default=300, ge=50, le=5000)
    progress_throttle_ms: int = Field(default=50, ge=10, le=1000)


class UiConfigModel(BaseModel):
    """Validated UI preferences section."""

    model_config = ConfigDict(extra="forbid")

    theme: ThemeMode = ThemeMode.SYSTEM
    remember_last_rules: bool = True
    check_updates_on_startup: bool = True


class AppSettingsModel(BaseModel):
    """Top-level configuration schema combining policy sections and saved presets."""

    model_config = ConfigDict(extra="forbid")

    naming: NamingConfigModel = Field(default_factory=NamingConfigModel)
    safety: SafetyConfigModel = Field(default_factory=SafetyConfigModel)
    performance: PerformanceConfigModel = Field(default_factory=PerformanceConfigModel)
    ui: UiConfigModel = Field(default_factory=UiConfigModel)
    presets: dict[str, NamingConfigModel] = Field(default_factory=dict)


def naming_to_domain(model: NamingConfigModel) -> RenameOptions:
    """Convert validated Pydantic naming config into an immutable domain RenameOptions."""
    return RenameOptions(
        prefix=model.prefix,
        suffix=model.suffix,
        separator=model.separator,
        case_style=model.case_style,
        keep_original_stem=model.keep_original_stem,
        order_by=model.order_by,
        extension_mode=model.extension_mode,
        counter=CounterOptions(
            enabled=model.counter.enabled,
            direction=model.counter.direction,
            start=model.counter.start,
            step=model.counter.step,
            width=model.counter.width,
            position=model.counter.position,
            allow_negative=model.counter.allow_negative,
        ),
        context=ContextOptions(
            placement=model.context.placement,
            slug_style=model.context.slug_style,
            on_missing=model.context.on_missing,
        ),
    )


def naming_from_domain(options: RenameOptions) -> NamingConfigModel:
    """Convert domain RenameOptions into a serializable Pydantic NamingConfigModel."""
    return NamingConfigModel(
        prefix=options.prefix,
        suffix=options.suffix,
        separator=options.separator,
        case_style=options.case_style,
        keep_original_stem=options.keep_original_stem,
        order_by=options.order_by,
        extension_mode=options.extension_mode,
        counter=CounterConfigModel(
            enabled=options.counter.enabled,
            direction=options.counter.direction,
            start=options.counter.start,
            step=options.counter.step,
            width=options.counter.width,
            position=options.counter.position,
            allow_negative=options.counter.allow_negative,
        ),
        context=ContextConfigModel(
            placement=options.context.placement,
            slug_style=options.context.slug_style,
            on_missing=options.context.on_missing,
        ),
    )


def to_domain_policy(model: AppSettingsModel) -> AppPolicy:
    """Convert validated AppSettingsModel into immutable domain AppPolicy."""
    return AppPolicy(
        naming=naming_to_domain(model.naming),
        safety=SafetyOptions(
            allow_overwrite=model.safety.allow_overwrite,
            on_error=model.safety.on_error,
            max_path_length=model.safety.max_path_length,
            allow_long_paths=model.safety.allow_long_paths,
            undo_history=model.safety.undo_history,
        ),
        performance=PerformanceOptions(
            async_threshold=model.performance.async_threshold,
            preview_debounce_ms=model.performance.preview_debounce_ms,
            ipc_batch_debounce_ms=model.performance.ipc_batch_debounce_ms,
            progress_throttle_ms=model.performance.progress_throttle_ms,
        ),
        ui=UiOptions(
            theme=model.ui.theme,
            remember_last_rules=model.ui.remember_last_rules,
            check_updates_on_startup=model.ui.check_updates_on_startup,
        ),
        presets={name: naming_to_domain(preset) for name, preset in model.presets.items()},
    )
