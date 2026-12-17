"""The field that starts everything is reachable by a screen reader, and it says what it is for.

Measured 2026-12-17 by driving the app with its semantics tree on: the new-project form exposed nothing at all
for the idea field - `textboxes-in-semantics: []` - while the real field sat in the DOM at 24,81 386x78. Flet
paints a TextField's floating label onto its canvas and exposes no semantics node for it, which the app
already knows: the caption and "when" fields are wrapped in ft.Semantics(label=..., textfield=True) for
exactly this reason, and the code says so where they are built. The idea field, the only one a person must
fill to make anything, was the one field left unwrapped.

What the wrapper gives, measured after it went in: a semantics node labelled "Your idea" with a real box
(380x72 at 430 wide), carrying the label in the language the app is in. Flet announces it as a group rather
than as a textbox - the same shape the caption field has - so this file claims what is true: the field is
named and reachable, not that it is announced as a text field. A screen reader user can now find the field by
its name, which they could not before.
"""
import pytest

# What Flet emits for a wrapped field: the label and a box. "textbox" would be better and is what the wrapper
# asks for; the tree does not say it, so the test does not claim it.
REACHABLE_ROLES = ("textbox", "group")


@pytest.mark.parametrize("lang,label", [("en", "Your idea"), ("ar", "فكرتك")])
def test_the_form_exposes_the_idea_field_by_its_name(app_factory, lang, label):
    a = app_factory(lang=lang)
    a.click_label("New project" if lang == "en" else "مشروع جديد", exact=True)
    shot = a.shot(f"/downloads/idea_field_{lang}.png", proves=f"the new-project form in {lang}")
    named = [n for n in a.nodes() if label in n["label"] and n["role"] in REACHABLE_ROLES]
    assert named, (
        f"nothing in the semantics tree carries the idea label {label!r}, so a screen reader cannot find the "
        f"field that starts every run: roles were {sorted({n['role'] for n in a.nodes()})}; frame {shot}")
    box = max(named, key=lambda n: n["w"] * n["h"])
    assert box["w"] > 0 and box["h"] > 0, f"the idea field's node has no hit area: {box}; frame {shot}"
    assert box["y"] + box["h"] <= 900, (
        f"the idea field's node is below the fold at 430x900, which is not where the field is: {box}; frame {shot}")
