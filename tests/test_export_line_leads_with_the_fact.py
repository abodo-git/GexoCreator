"""A pack with no video must not lead with the word "Exported".

The export line read "Telegram: Exported · the video file is missing, so this pack has nothing to post". Both
halves are true, but the first word is the claim: a line that opens with a success is skimmed as one, and the
person who skimmed it opens the pack and finds nothing to post. Same shape as 4eff2f4, where a failed
scheduled item was announced as "Done" before its failure was mentioned.

Pinned here: when the checks say there is nothing to post, the line leads with that fact and the status word
follows it; a healthy pack still leads with the status word; the raw order of the other warnings is not
disturbed; and the rule holds in both languages.
"""
from gexocreator.core.i18n import STRINGS
from gexocreator.ui.app import export_line

BROKEN = [{"kind": "video", "missing": True, "path": "/gone.mp4"}]
HEALTHY = [{"kind": "length", "seconds": 75, "max": 60}]


def test_a_pack_with_no_video_leads_with_the_fact():
    line = export_line("exported", BROKEN, "en", "Telegram")
    assert line.startswith(STRINGS["en"]["warn_video"]), line
    assert not line.startswith(STRINGS["en"]["exported"]), f"the line leads with the claim: {line}"
    assert STRINGS["en"]["exported"] in line, f"the status word is gone entirely: {line}"
    assert line.index(STRINGS["en"]["warn_video"]) < line.index(STRINGS["en"]["exported"]), line


def test_the_same_in_arabic():
    line = export_line("exported", BROKEN, "ar", "Telegram")
    assert line.startswith(STRINGS["ar"]["warn_video"]), line
    assert line.index(STRINGS["ar"]["warn_video"]) < line.index(STRINGS["ar"]["exported"]), line


def test_a_healthy_pack_still_leads_with_the_status():
    """The guard beside the two above: this change may not reorder a line that was already right."""
    line = export_line("exported", HEALTHY, "en", "Telegram")
    assert line.startswith(STRINGS["en"]["exported"]), line
    assert STRINGS["en"]["warn_length"].format(platform="Telegram", seconds=75, max=60) in line, line


def test_a_posted_pack_leads_with_posted():
    line = export_line("posted", [], "en", "Telegram")
    assert line == STRINGS["en"]["posted"], line


def test_the_other_warnings_keep_their_order_after_the_fact():
    checks = BROKEN + [{"kind": "aspect", "aspect": "1:1", "ok": "9:16"}]
    line = export_line("exported", checks, "en", "Telegram")
    aspect = STRINGS["en"]["warn_aspect"].format(platform="Telegram", aspect="1:1", ok="9:16")
    assert line.index(STRINGS["en"]["warn_video"]) < line.index(aspect) < line.index(STRINGS["en"]["exported"]), line


def test_an_unknown_warning_does_not_move_the_status():
    """Only a check that says there is nothing to post may lead; an unknown warning is still a footnote."""
    line = export_line("exported", [{"kind": "audio"}], "en", "Telegram")
    assert line.startswith(STRINGS["en"]["exported"]), line
    assert STRINGS["en"]["warn_unknown"] in line, line


def test_no_video_line_is_what_the_export_button_shows():
    """The handler must use this builder, not its own copy of the order - the copy is how the first word
    drifted in the first place."""
    import inspect
    from gexocreator.ui import app
    src = inspect.getsource(app)
    assert "export_line(r['status']" in src or 'export_line(r["status"]' in src, (
        "the export handler does not call export_line - it is building the line itself again")
