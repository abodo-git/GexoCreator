"""The end-of-list restore decides from the flush, not from a live reading of the list.

Measured at 1440 on the publish list: a flush can clamp the offset 50px below the maximum (664 to 614), and
while it is clamped the live reading says the list is not at its end. The loop used to re-read that live
reading on every attempt and stop on it, so a clamp the app could see was the one state where the restore
refused to run.
"""
from gexocreator.ui.app import restore_decision

GUARD = 350


def test_a_list_that_was_at_its_end_is_restored_after_a_flush():
    assert restore_decision(True, 5000, GUARD) == "scroll"


def test_the_old_live_read_would_have_stopped_here():
    """The predicate this replaced, on the state a clamp leaves: not at the end any more, so stop. That is
    the defect, and it is the reason the decision is taken at the flush instead."""
    live_at_end_after_a_clamp = False
    assert restore_decision(live_at_end_after_a_clamp, 5000, GUARD) == "stop"


def test_a_person_who_just_moved_the_list_is_left_alone():
    assert restore_decision(True, 100, GUARD) == "wait"
    assert restore_decision(True, GUARD - 1, GUARD) == "wait"
    assert restore_decision(True, GUARD, GUARD) == "scroll"


def test_a_list_that_was_not_at_its_end_is_never_touched():
    for ms in (0, 100, 5000):
        assert restore_decision(False, ms, GUARD) == "stop"
