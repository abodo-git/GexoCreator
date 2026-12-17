"""The push command is executed against a gate that is open, so its refusal is watched instead of read.

tools/push.sh was checked by reading it: the text said `set -o pipefail`, the text said "the whole suite",
the text said `exit 1`. Nobody ran it. Two things hid behind that.

First, the script named `#!/bin/sh`, and /bin/sh here is dash, where `set -o pipefail` is not an option at
all - a special builtin that fails takes a non-interactive shell down with it, so the shipped script exited
2 at its own first line and did nothing else. The one push made with it worked because the command typed by
hand was `bash tools/push.sh`; the file as shipped would have refused nothing and pushed nothing.

Second, a refusal nobody watches is a claim. These tests run the real script, with a stub gate and a stub
git, and assert what happened: an open gate stops the push before the token is read, a closed one pushes,
the push's own return code is printed, and the vault is gone either way. The planted script at the end
pushes before it asks, so the assertions here are shown failing on the defect they exist for.

The vault path is overridable (GEXO_VAULT) so this can run without touching /home/sandbox/.vault. The
default is still that path: nothing about the real push changes.
"""
import os
import re
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUSH = os.path.join(ROOT, "tools", "push.sh")

RED_LINE = ("units: 3 of 8 shards green on tree-aaaaaaa (deadbee), 10 passed so far - NOT a full pass; "
            "measurements: 0 reused, 0 fresh")
GREEN_LINE = ("units: 10 passed, 0 failed, 0 skipped across 8 shards on tree-aaaaaaa (deadbee) in 3.0s - "
              "the whole suite, every shard, same tree, 10 of 10 tests counted; measurements: 0 reused, "
              "10 fresh")

STATUS_STUB = '''import os
import sys
browser = "--browser" in sys.argv[1:]
if browser:
    print(os.environ["GEXO_TEST_BROWSER_LINE"])
else:
    print(os.environ["GEXO_TEST_UNITS_LINE"])
'''

GIT_STUB = '''#!/bin/sh
printf '%s\\n' "$*" > "$GEXO_TEST_MARKER"
exit "${GEXO_TEST_PUSH_RC:-0}"
'''


def interpreter():
    """The shell the script itself names, because that is the one a person running it gets."""
    with open(PUSH, encoding="utf-8") as f:
        first = f.readline().strip()
    assert first.startswith("#!"), f"tools/push.sh has no shebang: {first!r}"
    named = first[2:].split()
    if os.path.basename(named[0]) == "env":
        named = named[1:]
    found = shutil.which(named[0])
    assert found, f"the shell tools/push.sh names does not exist here: {named[0]}"
    return found


def build(tmp_path, units_line=GREEN_LINE, browser_line=GREEN_LINE, push_rc=0, script=None):
    """A throwaway tree with a stub gate, a stub git, and a vault the script is allowed to wipe."""
    tree = tmp_path / "tree"
    (tree / "tools").mkdir(parents=True)
    (tree / "tools" / "units.py").write_text(STATUS_STUB, encoding="utf-8")
    (tree / "tools" / "push.sh").write_text(script if script is not None else open(PUSH, encoding="utf-8").read(),
                                            encoding="utf-8")
    bin_dir = tree / "bin"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text(GIT_STUB, encoding="utf-8")
    git.chmod(0o755)
    vault = tree / "vault" / "github-token-abodo-git-cf9c87"
    vault.mkdir(parents=True)
    (vault / "username").write_text("someone", encoding="utf-8")
    (vault / "password").write_text("a-token", encoding="utf-8")
    (vault / "username").chmod(0o600)
    (vault / "password").chmod(0o600)
    marker = tree / "pushed.txt"
    env = dict(os.environ)
    env.update({
        "PATH": f"{bin_dir}{os.pathsep}{env.get('PATH', '')}",
        "GEXO_VAULT": str(vault),
        "GEXO_TEST_UNITS_LINE": units_line,
        "GEXO_TEST_BROWSER_LINE": browser_line,
        "GEXO_TEST_MARKER": str(marker),
        "GEXO_TEST_PUSH_RC": str(push_rc),
    })
    return tree, vault, marker, env


def run(tree, env, script=None):
    path = os.path.join(str(tree), "tools", "push.sh")
    return subprocess.run([interpreter(), path], cwd=str(tree), env=env, capture_output=True, text=True,
                          timeout=60)


def test_the_shell_the_script_names_can_set_pipefail():
    """The rule the parent asked for is only a rule if the shell that runs the script has it."""
    probe = subprocess.run([interpreter(), "-c", "set -o pipefail; false | true"], capture_output=True,
                           text=True)
    # exactly 1: a shell that honours pipefail reports the left side's failure. 0 is a shell that ignored
    # the option and reported the right side; 2 is a shell that does not have the option at all and died
    # on it, which is what this file was written for - an earlier `!= 0` here would have passed on dash.
    assert probe.returncode == 1, (
        f"{os.path.basename(interpreter())} does not honour `set -o pipefail` (a failing left side of a "
        f"pipeline still exited 0), so the script's own first line protects nothing")


def test_an_open_gate_stops_the_push_before_the_token_is_read(tmp_path):
    tree, vault, marker, env = build(tmp_path, units_line=RED_LINE)
    done = run(tree, env)
    assert done.returncode == 1, f"an open gate did not stop the push: rc {done.returncode}, {done.stderr[-400:]}"
    assert "not green" in done.stderr, f"the refusal did not say why: {done.stderr[-400:]!r}"
    assert not marker.exists(), "the push ran anyway on a tree whose gate was open"
    # This assertion used to read `assert vault.exists(), "the token was read for a push that never happened"`,
    # which pinned the leak instead of the rule: the refusal path exited 1 before the wipe at the end of the
    # script, so a token written ahead of a refused push stayed on disk. The rule is that the token does not
    # outlive the command, on every path, so the refusal is checked the same way a success is (2026-12-17).
    assert not vault.exists(), "a refused push left the decrypted token on disk"


def test_an_open_browser_gate_stops_the_push_too(tmp_path):
    tree, vault, marker, env = build(tmp_path, browser_line=RED_LINE)
    done = run(tree, env)
    assert done.returncode == 1, f"an open browser gate did not stop the push: rc {done.returncode}"
    assert "browser" in done.stderr, f"the refusal did not name the browser gate: {done.stderr[-400:]!r}"
    assert not marker.exists(), "the push ran with the browser gate open"
    assert not vault.exists(), "a refused push left the decrypted token on disk"


def test_a_closed_gate_pushes_and_prints_the_return_code(tmp_path):
    tree, vault, marker, env = build(tmp_path)
    done = run(tree, env)
    assert done.returncode == 0, f"a green tree did not push: rc {done.returncode}, {done.stderr[-400:]}"
    assert marker.exists(), "a green tree produced no push"
    assert "push origin HEAD:main" in marker.read_text(encoding="utf-8"), marker.read_text(encoding="utf-8")
    assert "PUSH_RC=0" in done.stdout, f"the push's own return code was not printed: {done.stdout!r}"
    assert not vault.exists(), "the token outlived the command that needed it"


def test_a_failed_push_prints_its_own_code_and_still_wipes_the_token(tmp_path):
    tree, vault, marker, env = build(tmp_path, push_rc=7)
    done = run(tree, env)
    assert done.returncode == 7, f"a failed push reported rc {done.returncode}, not the push's own 7"
    assert "PUSH_RC=7" in done.stdout, f"the failing push's code was not printed: {done.stdout!r}"
    assert not vault.exists(), "the token survived a failed push"


def test_the_checks_above_can_fail_on_a_script_that_pushes_first(tmp_path):
    """A planted script that pushes before it asks: the assertions above are shown failing on the defect."""
    planted = "#!/usr/bin/env bash\ngit push origin HEAD:main\nprintf 'PUSH_RC=0\\n'\n"
    tree, vault, marker, env = build(tmp_path, units_line=RED_LINE, script=planted)
    done = run(tree, env)
    assert done.returncode == 0 and marker.exists(), (
        "the planted script did not push on an open gate, so this file's central assertion proves nothing")
