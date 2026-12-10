"""The remembered offset must not outlive the content it was measured from."""

from gexocreator.ui.app import restore_target


def test_a_remembered_offset_is_used_while_the_content_is_unchanged():
    assert restore_target(664, 664) == 664


def test_a_content_that_grew_invalidates_the_remembered_offset():
    # a row added while the bar was up: the end is further than the number we remembered
    assert restore_target(664, 800) == -1


def test_a_transient_short_extent_does_not_invalidate_the_remembered_offset():
    # the removal path's one-pass dip: 1369 - 705 = 664, then 1319 - 705 = 614
    assert restore_target(664, 614) == 664


def test_no_remembered_offset_falls_back_to_the_live_end():
    assert restore_target(None, 664) == -1
    assert restore_target(None, None) == -1


def test_an_unreported_live_extent_still_uses_the_remembered_offset():
    assert restore_target(664, None) == 664
