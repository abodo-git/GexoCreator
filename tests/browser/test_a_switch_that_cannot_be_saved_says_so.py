"""The switch the app offers must not do nothing when it cannot be written down.

switch_voice() and switch_text() change the project in memory and then call naming.save_project with nothing
catching a failure. On a read-only home or a full disk the write raises out of the click handler: no sentence
appears, run_project never starts, and the file on disk still names the model whose allowance is spent - so
the next launch offers the same switch again. The button the card offers as the way out of a spent quota
looks broken, and the person is told nothing.
"""
import json
import os

import pytest

from .harness import seed_project
from .quota_stubs import OTHER, stub  # noqa: F401  (the fixture is used by name)

# the whole sentence, so the i18n coverage guard can find it by exact text
EXPECTED = "the switch could not be saved, so the project still uses the old model - try again"
NOT_SAVED_EN = "the switch could not be saved"


def _seed(home):
    import time as _t
    os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
    with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
        f.write("stub-key")
    with open(os.path.join(home, "settings.json"), "w") as f:
        json.dump({"ui_lang": "en", "text_model": "", "tts_model": "",
                   "tts_bench": {"gemini-3.8-flash-tts": _t.time() + 3600}}, f)
    p = seed_project(home, title="Quota project", stage="script", voice_model="gemini-3.8-flash-tts")
    from gexocreator.core.project import Project, Scene
    proj = Project.load(p)
    proj.scenes = [Scene(title=f"S{i}", narration=f"line {i}", duration=0) for i in range(12)]
    proj.save(p)
    return p


def test_a_voice_switch_that_cannot_be_written_down_says_so(app_factory, stub):
    a = app_factory(seed=_seed)
    a.click_label("Quota project")
    assert a.wait_for_text("stopped before its video"), a.texts()[:400]
    a.click_label("Continue")
    assert a.wait_for_text("no requests left today", timeout=40), a.texts()[:600]
    a.page.wait_for_timeout(1500)
    folder = os.path.join(a.home, "projects")
    os.chmod(folder, 0o500)                 # the project can no longer be written
    try:
        a.click_label("Switch voice model")
        said = a.wait_for_text(NOT_SAVED_EN, timeout=10)
        shot = a.shot("/downloads/switch_not_saved_en.png",
                      proves="the sentence the screen shows when the offered voice switch cannot be saved")
        texts = a.texts()
    finally:
        os.chmod(folder, 0o700)
    assert said, f"the switch was pressed and the screen said nothing; it says {texts[:400]!r}; frame {shot}"
