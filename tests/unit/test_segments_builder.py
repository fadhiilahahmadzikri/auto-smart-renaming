"""Unit tests verifying blueprint naming slot composition and counter behavior."""

from __future__ import annotations

from autosmartrename.core.builder import compose_filename
from autosmartrename.core.enums import (
    CaseStyle,
    ContextPlacement,
    CounterPosition,
    Direction,
    IssueCode,
)
from autosmartrename.core.models import ContextOptions, CounterOptions, RenameOptions
from autosmartrename.core.segments import format_counter_segment


def test_blueprint_slot_examples() -> None:
    # 1. prefix=screenshot, counter inc start 123, placement=end
    opts_end = RenameOptions(
        prefix="screenshot",
        keep_original_stem=False,
        counter=CounterOptions(enabled=True, direction=Direction.INCREMENT, start=123, width=3),
        context=ContextOptions(placement=ContextPlacement.END),
    )
    _, name_end = compose_filename("IMG_0042", ".png", opts_end, "123", "demo_project_landing_page")
    assert name_end == "screenshot_123_demo_project_landing_page.png"

    # 2. placement=after_prefix -> screenshot_demo_project_landing_page_123.png
    opts_after = RenameOptions(
        prefix="screenshot",
        keep_original_stem=False,
        counter=opts_end.counter,
        context=ContextOptions(placement=ContextPlacement.AFTER_PREFIX),
    )
    _, name_after = compose_filename(
        "IMG_0042", ".png", opts_after, "123", "demo_project_landing_page"
    )
    assert name_after == "screenshot_demo_project_landing_page_123.png"

    # 3. prefix=shot, suffix=v2, placement=before_suffix
    opts_before = RenameOptions(
        prefix="shot",
        suffix="v2",
        keep_original_stem=False,
        counter=CounterOptions(enabled=True, start=1, width=3),
        context=ContextOptions(placement=ContextPlacement.BEFORE_SUFFIX),
    )
    _, name_before = compose_filename(
        "IMG_0042", ".png", opts_before, "001", "demo_project_landing_page"
    )
    assert name_before == "shot_001_demo_project_landing_page_v2.png"

    # 4. decrement start 10 step 1, keep original stem -> IMG_0042_10.png, IMG_0043_9.png
    opts_dec = RenameOptions(
        keep_original_stem=True,
        counter=CounterOptions(
            enabled=True, direction=Direction.DECREMENT, start=10, step=1, width=1
        ),
    )
    seg0, err0 = format_counter_segment(0, opts_dec.counter)
    seg1, err1 = format_counter_segment(1, opts_dec.counter)
    assert err0 is None and err1 is None
    assert compose_filename("IMG_0042", ".png", opts_dec, seg0, None)[1] == "IMG_0042_10.png"
    assert compose_filename("IMG_0043", ".png", opts_dec, seg1, None)[1] == "IMG_0043_9.png"


def test_counter_negative_and_before_stem_and_case_style() -> None:
    neg_opts = CounterOptions(enabled=True, direction=Direction.DECREMENT, start=1, step=2)
    seg, issue = format_counter_segment(1, neg_opts)
    assert seg is None
    assert issue is not None and issue.code == IssueCode.NEGATIVE_COUNTER

    allow_neg = CounterOptions(
        enabled=True, direction=Direction.DECREMENT, start=1, step=2, width=2, allow_negative=True
    )
    seg_ok, err = format_counter_segment(1, allow_neg)
    assert err is None and seg_ok == "-01"

    opts = RenameOptions(
        separator="-",
        case_style=CaseStyle.UPPER,
        counter=CounterOptions(enabled=True, position=CounterPosition.BEFORE_STEM, width=2),
    )
    _, result = compose_filename("shot", ".png", opts, "01", None)
    assert result == "01-SHOT.png"
