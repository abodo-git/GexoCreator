"""A script that removes something cleans up on every way out, not just the way out at the end.

tools/push.sh shipped with its wipe at the end and a refusal that exits above it, so the one path that exists
because a token may already have been written - the gate is open, nothing is pushed - was the path that left the
decrypted token on disk (found 2026-12-17). The shape is not specific to that file: cleanup at the end plus any
exit above it is the same hole, and a shell script is where it hides, because the exit and the cleanup can be
forty lines apart and both look right.

So the population is checked. A shell script that removes something and can leave before its last removal must
do that removal in a trap, which runs on every exit; and a Python module that removes something and can return
early must register the cleanup (atexit) or hold it in a finally. The Python half is checked by reading for the
registration rather than by tracing a run, and that is said here rather than implied.

The red proof is the file that actually shipped: the scan run over tools/push.sh as it was at 389ab91 reports
the hole, and the same scan over this tree reports nothing.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REMOVAL = re.compile(r"^\s*rm\s+-", re.M)
# anywhere on the line, not only at its start: the exit that caused the leak was written
# as `*) say "..."; exit 1 ;;`, which a line-anchored pattern never saw.
EXIT = re.compile(r"\bexit\s+\d+")
TRAP = re.compile(r"\btrap\s+\S+\s+(EXIT|ERR|0)\b")


def shell_scripts():
    paths = sorted(glob.glob(os.path.join(ROOT, "tools", "*.sh")))
    paths += sorted(glob.glob(os.path.join(ROOT, "*.sh")))
    return [(p, open(p, encoding="utf-8").read()) for p in paths if os.path.exists(p)]


def cleanup_an_exit_can_skip(script):
    """(True, why) when the script can leave between a removal and the last removal it makes, with no trap."""
    if not REMOVAL.search(script):
        return False, "it removes nothing"
    if TRAP.search(script):
        return False, "it cleans up in a trap"
    last_removal = max(m.start() for m in REMOVAL.finditer(script))
    early = [m.group(0).strip() for m in EXIT.finditer(script) if m.start() < last_removal]
    if early:
        return True, f"it can leave at {early[0]} before the removal at the end"
    return False, "every exit is after the removal"


def offenders(scripts):
    return [(os.path.relpath(path, ROOT), why) for path, text in scripts
            for bad, why in [cleanup_an_exit_can_skip(text)] if bad]


def test_no_script_removes_something_a_later_exit_can_skip():
    bad = offenders(shell_scripts())
    assert not bad, (
        "these scripts can exit before the cleanup at the end, so the thing they remove stays behind on that "
        f"path: {bad}")


def test_the_scan_flags_the_header_that_shipped_with_the_leak():
    """tools/push.sh as it was at 389ab91: the wipe at the end, the refusal above it, no trap."""
    shipped = (
        "#!/usr/bin/env bash\nset -o pipefail\n"
        'case "$units_line" in\n  *"the whole suite"*) ;;\n  *) exit 1 ;;\nesac\n'
        "git push origin HEAD:main\nrc=$?\necho \"PUSH_RC=$rc\"\n"
        'rm -rf "$(dirname "$VAULT")"\nexit $rc\n'
    )
    bad, why = cleanup_an_exit_can_skip(shipped)
    assert bad, f"the scan did not flag the script that shipped with the leak: {why}"
    assert "exit 1" in why, why


def test_a_trap_is_the_fix():
    fixed = (
        "#!/usr/bin/env bash\nset -o pipefail\nVAULT=/x\n"
        'wipe() { rm -rf "$VAULT"; }\ntrap wipe EXIT\n'
        'case "$units_line" in\n  *"the whole suite"*) ;;\n  *) exit 1 ;;\nesac\n'
        "git push origin HEAD:main\nexit $?\n"
    )
    bad, why = cleanup_an_exit_can_skip(fixed)
    assert not bad, f"the scan flags a script that cleans up in a trap: {why}"


def test_a_script_with_no_early_exit_is_left_alone():
    fine = "#!/bin/sh\nset -e\nrm -rf /tmp/x\necho done\n"
    bad, why = cleanup_an_exit_can_skip(fine)
    assert not bad, f"the scan flags a script whose only exit is its end: {why}"


def test_a_python_module_that_removes_registers_its_cleanup():
    """The Python half: a module that removes something and can return early must register the cleanup."""
    unregistered = []
    for path in sorted(glob.glob(os.path.join(ROOT, "tools", "*.py"))):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if not re.search(r"os\.(remove|unlink|rmdir)\(|shutil\.rmtree\(", text):
            continue
        if not re.search(r"atexit\.register\(|finally:", text):
            unregistered.append(os.path.relpath(path, ROOT))
    assert not unregistered, (
        f"these modules remove something with no registered cleanup, so an early return skips it: {unregistered}")
