"""A script is run by the shell it names, and a shell script that needs bash says bash.

On 2026-12-17 tools/push.sh shipped naming #!/bin/sh next to `set -o pipefail`. /bin/sh here is dash, where
that option does not exist and a failing special builtin ends a non-interactive shell, so the file exited 2
on its own first line: it refused nothing and pushed nothing. It was found by accident - a test that had been
written to watch the script refuse ran it through its shebang and saw the script die instead. Every push made
with it had been made by typing `bash tools/push.sh`, and that explicit interpreter is exactly what made a
dead guard look alive.

So the population is checked, not just that one file:

  * no script under tools/ or the root names a non-bash shell and then uses a bash-only feature;
  * no test exercises a repo script through an explicit interpreter instead of the shebang the script names.

Both checks are green on the tree they were added to - the four remaining /bin/sh scripts
(tools/live_usage_check.sh, tools/live_voice_check.sh, tools/tts_probe.sh, run.sh) use no bashism - and both
are shown failing on the shape they exist for: the scan flags the header tools/push.sh actually shipped with
at 8e3e1c6, and flags a planted test line that names bash for a repo script.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A feature the shell in the shebang has to have. Each is something dash either rejects outright or quietly
# does not do, so a script using one of these and naming /bin/sh is the push.sh shape again.
BASHISMS = [
    (re.compile(r"^\s*set\s+-o\s+pipefail", re.M), "set -o pipefail"),
    (re.compile(r"\[\["), "[[ ]]"),
    (re.compile(r"<<<"), "<<< here-string"),
    (re.compile(r"^\s*function\s+\w+\s*\(", re.M), "function keyword"),
    (re.compile(r"^\s*declare\b", re.M), "declare"),
    (re.compile(r"^\s*shopt\b", re.M), "shopt"),
    (re.compile(r"\+=|\w+=\([^)]*\)"), "arrays or += on a string"),
    (re.compile(r"\$\'"), "$'...' quoting"),
    (re.compile(r"wait\s+-n\b"), "wait -n"),
    (re.compile(r"&>>|\|&"), "&>> or |&"),
    (re.compile(r"^\s*source\s+\S", re.M), "source (use . in sh)"),
    (re.compile(r"echo\s+-e\b"), "echo -e"),
]

# What a test looks like when it runs a repo script through an interpreter of its own choosing.
EXPLICIT = re.compile(r"""\[\s*['"](?:/bin/)?(?:ba)?sh['"]""")
REPO_SCRIPT = re.compile(r"""(?:tools/[\w./-]+\.sh|run\.sh)""")


def shebang_shell(text):
    """The interpreter the first line names, by basename; "" when there is no shebang."""
    first = (text.splitlines() or [""])[0].strip()
    if not first.startswith("#!"):
        return ""
    parts = first[2:].split()
    if not parts:
        return ""
    if os.path.basename(parts[0]) == "env" and len(parts) > 1:
        return os.path.basename(parts[1])
    return os.path.basename(parts[0])


def bashisms(text):
    return [name for pattern, name in BASHISMS if pattern.search(text)]


def shell_scripts():
    """Every shell script a person here can run: tools/*.sh and the root-level ones."""
    paths = sorted(glob.glob(os.path.join(ROOT, "tools", "*.sh")))
    paths += sorted(glob.glob(os.path.join(ROOT, "*.sh")))
    return [(p, open(p, encoding="utf-8").read()) for p in paths if os.path.exists(p)]


def scripts_needing_a_bash_shebang(scripts):
    """(name, features) for every script whose shell cannot do what its body asks of it."""
    out = []
    for path, text in scripts:
        shell = shebang_shell(text)
        if not shell or shell.startswith("bash"):
            continue
        used = bashisms(text)
        if used:
            out.append((os.path.relpath(path, ROOT), used))
    return out


def explicit_interpreter_over_a_script(source):
    """Lines that run a repo script through a shell named by the test instead of by the script."""
    out = []
    for number, line in enumerate(source.splitlines(), 1):
        if EXPLICIT.search(line) and REPO_SCRIPT.search(line):
            out.append((number, line.strip()))
    return out


def test_no_script_uses_bash_without_naming_bash():
    bad = scripts_needing_a_bash_shebang(shell_scripts())
    assert not bad, (
        "these scripts ask for something their shell cannot do, so running them as their shebang says to "
        f"does nothing or dies: {bad}")


def test_the_scan_flags_the_header_that_shipped_as_a_dead_guard():
    """The header tools/push.sh actually shipped with at 8e3e1c6: /bin/sh next to pipefail."""
    shipped = "#!/bin/sh\nset -o pipefail\n\necho hi\n"
    assert shebang_shell(shipped) == "sh"
    assert "set -o pipefail" in bashisms(shipped)
    bad = scripts_needing_a_bash_shebang([("tools/push.sh", shipped)])
    assert bad and bad[0][1] == ["set -o pipefail"], f"the scan did not flag the shipped header: {bad}"


def test_a_bash_script_may_use_bash_features():
    fine = "#!/usr/bin/env bash\nset -o pipefail\n[[ -n x ]] && echo yes\n"
    assert shebang_shell(fine) == "bash"
    assert not scripts_needing_a_bash_shebang([("tools/x.sh", fine)])


def test_no_test_runs_a_repo_script_through_its_own_interpreter():
    offenders = []
    for path in sorted(glob.glob(os.path.join(ROOT, "tests", "**", "*.py"), recursive=True)):
        # This file holds the defect on purpose, as a fixture, so it is the one file the scan cannot read
        # without flagging its own example.
        if os.path.basename(path) == os.path.basename(__file__):
            continue
        with open(path, encoding="utf-8") as f:
            for number, line in explicit_interpreter_over_a_script(f.read()):
                offenders.append((os.path.relpath(path, ROOT), number, line))
    assert not offenders, (
        "a test that names the interpreter itself cannot see a script die on its own shebang, which is how "
        f"a dead guard looks alive: {offenders}")


def test_that_scan_flags_a_planted_explicit_interpreter():
    planted = '    done = subprocess.run(["bash", "tools/push.sh"], capture_output=True)\n'
    assert explicit_interpreter_over_a_script(planted), "the scan does not see an explicit interpreter"
    clean = '    done = subprocess.run([interpreter(), "tools/push.sh"], capture_output=True)\n'
    assert not explicit_interpreter_over_a_script(clean), "the scan flags the shebang-following form"
