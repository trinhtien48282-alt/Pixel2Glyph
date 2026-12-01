"""Character sets and density ordering."""

import pytest

from pixel2glyph.core.character_mapper import (
    CharsetError,
    CharsetName,
    get_glyphs,
    ink_coverage,
    order_by_density,
)


def test_named_sets_run_lightest_to_densest() -> None:
    assert get_glyphs(CharsetName.STANDARD) == ".:-=+*#%@"
    assert get_glyphs(CharsetName.BLOCKS) == "░▒▓█"
    assert get_glyphs(CharsetName.BINARY) == "01"


def test_extended_set_is_unique_and_ordered_at_the_ends() -> None:
    glyphs = get_glyphs(CharsetName.EXTENDED)
    assert len(glyphs) == 70
    assert len(set(glyphs)) == 70
    assert glyphs[0] == " "
    assert glyphs[-1] == "$"


def test_named_set_ends_have_measured_density_order() -> None:
    assert ink_coverage(" ") == 0.0
    assert ink_coverage(".") < ink_coverage("#") < ink_coverage("@")
    assert ink_coverage("0") > 0 and ink_coverage("1") > 0


def test_custom_set_sorted_by_ink() -> None:
    assert get_glyphs(CharsetName.CUSTOM, "@ .") == " .@"
    assert order_by_density("M.") == ".M"


def test_custom_set_removes_duplicates_and_is_idempotent() -> None:
    once = order_by_density("..@@ M")
    assert len(once) == 4
    assert order_by_density(once) == once


def test_single_character_set_works() -> None:
    assert order_by_density("x") == "x"


def test_empty_custom_set_rejected() -> None:
    with pytest.raises(CharsetError):
        order_by_density("")


def test_non_printable_rejected() -> None:
    with pytest.raises(CharsetError):
        order_by_density("a\nb")


def test_character_the_font_lacks_rejected() -> None:
    with pytest.raises(CharsetError):
        order_by_density("a\U0001f600")


def test_unknown_set_name_rejected() -> None:
    with pytest.raises(ValueError):
        get_glyphs("nope")
