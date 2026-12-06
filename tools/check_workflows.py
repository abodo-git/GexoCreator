#!/usr/bin/env python3
"""Parse every workflow under .github/workflows and print its jobs and steps.

Why this is a script and not a step in the workflow: a workflow file with a YAML error cannot run any step,
so the check that would catch a broken workflow file cannot live inside it. On 6 Dec two CI commits were
pushed with the defect in the workflow itself - a step name containing a second colon, which YAML reads as a
mapping inside a plain scalar, produced a run that reported failure with no jobs at all. A run with no jobs is
not a red suite; it is a workflow that never parsed.

Run it before pushing a workflow change. It exits 1 and names the file, line and column when a workflow does
not parse, and prints "file: job -> N steps" with each step, so a missing or renamed step is visible too.
"""
from __future__ import annotations

import glob
import sys

try:
    import yaml
except ImportError:                                    # pragma: no cover - the runner has it
    print("pyyaml is not installed: pip install pyyaml", file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    paths = sorted(glob.glob(".github/workflows/*.yml") + glob.glob(".github/workflows/*.yaml"))
    if not paths:
        print("no workflows found under .github/workflows", file=sys.stderr)
        return 1
    bad = 0
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                doc = yaml.safe_load(f)
        except yaml.YAMLError as ex:
            mark = getattr(ex, "problem_mark", None)
            where = f" line {mark.line + 1}, column {mark.column + 1}" if mark else ""
            print(f"{path}: DOES NOT PARSE{where}: {getattr(ex, 'problem', ex)}")
            bad += 1
            continue
        if not isinstance(doc, dict) or "jobs" not in doc:
            print(f"{path}: no jobs key, so GitHub would create no jobs from it")
            bad += 1
            continue
        for job, body in (doc.get("jobs") or {}).items():
            steps = (body or {}).get("steps") or []
            print(f"{path}: {job} -> {len(steps)} steps")
            for i, step in enumerate(steps, 1):
                print(f"   {i}. {step.get('name') or step.get('uses') or '(unnamed)'}")
    if bad:
        print(f"\n{bad} workflow file(s) would not produce a job")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
