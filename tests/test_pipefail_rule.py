"""A pipeline's exit status is its last command's, so `pytest -q | tail -4` passes whatever pytest did.

On 8 Dec a commit went up red because the command that made it was `pytest ... | tail -4 && git commit`: the
`&&` read tail's status, not pytest's. The rule is cheap to state and easy to lose, so it is checked here
against the real workflow files and the real scripts: any step that pipes must set pipefail, and any script
that gates a commit or a push must too. The first test proves this check can fail on the defect it exists for.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pipes(script: str) -> bool:
    """True when the script runs a pipeline. `||` is a fallback, not a pipe."""
    return bool(re.search(r"(?<!\|)\|(?!\|)", script))


POWERSHELL_STOP = "$ErrorActionPreference = 'Stop'"


POWERSHELL_ONLY = re.compile(r"\$env:|\$LASTEXITCODE|\b(Get-ChildItem|Test-Path|Select-Object|Format-Table|"
                            r"ForEach-Object|Where-Object|Write-Host|New-Item|Copy-Item)\b")


def looks_like_powershell(script: str) -> bool:
    """A PowerShell step is recognised by constructs bash does not have, not by the workflow's `shell:` key:
    this reader does not parse YAML. `$f` and `$(...)` are not evidence - bash scripts here use them too, and
    the first attempt at this classified three bash steps as PowerShell and failed them for the wrong reason."""
    if "set -o pipefail" in script or re.search(r"^\s*set -e", script, re.M):
        return False
    return bool(POWERSHELL_ONLY.search(script))


def missing_pipefail(script: str) -> bool:
    """A pipeline whose status is the last command's hides a failure - in either shell.

    bash fixes it with `set -o pipefail`; PowerShell, where a pipeline's status is the last cmdlet's too, fixes
    it with `$ErrorActionPreference = 'Stop'`, which turns a failed command into a terminating one instead of a
    value that flows on. Both are accepted, and neither is accepted for the other's shell: a pwsh step with
    `pipefail` in it would be a comment, not a setting."""
    if not pipes(script):
        return False
    if looks_like_powershell(script):
        return POWERSHELL_STOP not in script and "ErrorActionPreference" not in script
    return "pipefail" not in script


def run_blocks(path):
    """Every `run:` body in a workflow file as (label, script), read without a YAML parser: the check must
    not depend on a library the CI requirements do not install."""
    out = []
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        indent, rest = len(m.group(1)), m.group(2).strip()
        if rest and rest not in ("|", ">", "|-", ">-"):
            out.append((f"{os.path.basename(path)}:{i + 1}", rest))
            i += 1
            continue
        body, start = [], i + 1
        i += 1
        while i < len(lines):
            ln = lines[i]
            if ln.strip() and (len(ln) - len(ln.lstrip())) <= indent:
                break
            body.append(ln)
            i += 1
        out.append((f"{os.path.basename(path)}:{start + 1}", "\n".join(body)))
    return out


def gate_scripts():
    """Scripts that make a commit or a push: those are the ones whose status must not be tail's."""
    paths = [os.path.join(ROOT, "run.sh")] + sorted(glob.glob(os.path.join(ROOT, "tools", "*.sh")))
    out = []
    for p in paths:
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            text = f.read()
        if "git commit" in text or "git push" in text:
            out.append((os.path.basename(p), text))
    return out


def test_the_check_fails_on_a_pipeline_without_pipefail():
    assert missing_pipefail("python -m pytest tests/ -q | tail -4 && git commit -m x")
    assert not missing_pipefail("set -o pipefail\npython -m pytest tests/ -q | tail -4 && git commit -m x")
    assert not missing_pipefail("python -m pytest tests/ -q || true")
    assert not missing_pipefail("python -m pytest tests/ -q")


def test_every_workflow_step_that_pipes_sets_pipefail():
    bad = [(label, script[:200]) for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
           for label, script in run_blocks(path) if missing_pipefail(script)]
    assert not bad, f"a step pipes without pipefail, so its status is the last command's: {bad}"


def test_any_script_that_gates_a_commit_or_push_sets_pipefail():
    bad = [p for p, text in gate_scripts() if missing_pipefail(text)]
    assert not bad, f"these scripts gate a commit or a push behind a pipeline: {bad}"


def test_the_scan_reads_a_planted_step_and_flags_only_the_bad_one(tmp_path):
    """The predicate being right is not the same as the reader being right: this plants a two-step workflow
    and asks the same code that reads the real files to find exactly the step that pipes without pipefail."""
    f = tmp_path / "w.yml"
    f.write_text("jobs:\n  j:\n    steps:\n"
                 "      - name: good\n        run: |\n          set -o pipefail\n          pytest -q | tail -3\n"
                 "      - name: bad\n        run: |\n          pytest -q | tail -3\n", encoding="utf-8")
    bad = [(label, script) for label, script in run_blocks(str(f)) if missing_pipefail(script)]
    assert len(bad) == 1, bad
    assert "pytest -q | tail -3" in bad[0][1], bad
