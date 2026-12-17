"""The command that pushes asks the gates first, and a pipeline's status is never its own answer.

Two rules, both learned the hard way on this repo: a `pytest ... | tail` chain let a failing run through because
tail exited 0 (2026-12-17, a red test committed), and a push is only honest on a tree whose gates have closed. Both
belong in the script that actually pushes, not in whoever is at the keyboard - tools/push.sh is that script now, and
this file holds it to both rules, including a planted script that does it wrong so the check can be seen to fail.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUSH = os.path.join(ROOT, "tools", "push.sh")


def _text():
    with open(PUSH, encoding="utf-8") as f:
        return f.read()


def pushes_before_asking(script: str) -> bool:
    """True when the script pushes without asking both gate statuses first."""
    push = script.find("git push")
    if push < 0:
        return False
    units = script.find("units.py status")
    browser = script.find("units.py status --browser")
    return units < 0 or browser < 0 or push < units or push < browser


def test_the_push_script_exists_and_sets_pipefail():
    assert os.path.exists(PUSH), "there is no single command that pushes, so the rules live in nobody's hands"
    assert "set -o pipefail" in _text()


def test_it_asks_both_gates_before_it_pushes():
    assert not pushes_before_asking(_text()), "tools/push.sh pushes before asking the gates"


def test_it_refuses_when_a_gate_is_not_green():
    text = _text()
    assert "the whole suite" in text, "the script does not read the gate's own green line"
    assert "exit 1" in text


def test_it_wipes_the_token_and_prints_the_return_code():
    text = _text()
    assert "PUSH_RC=" in text, "a push whose rc nobody prints is a push nobody can check"
    # The literal path moved into $VAULT on 2026-12-17, when the refusal became executable: the test in
    # test_the_push_command_refuses_out_loud.py runs this script against a throwaway vault, so the wipe has
    # to follow the variable. That test watches the directory actually disappear; this one keeps the line.
    assert 'rm -rf "$(dirname "$VAULT")"' in text, "the decrypted secret outlives the command that needed it"


def test_the_check_can_fail_on_a_script_that_pushes_first():
    bad = "#!/bin/sh\ngit push origin HEAD:main\npython3 tools/units.py status\n"
    assert pushes_before_asking(bad), "the check does not see a script that pushes before asking"
    good = ("#!/bin/sh\nset -o pipefail\npython3 tools/units.py status\n"
            "python3 tools/units.py status --browser\ngit push origin HEAD:main\n")
    assert not pushes_before_asking(good), "the check flags a script that does it right"
