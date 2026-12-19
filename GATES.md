# Gates and push

Two commands a fresh run needs, kept in the repo because /tmp does not survive.

## The two gates

Both run through the same runner. One invocation is one window of about 100s: it measures what it can,
runs what fits, and exits 2 when the suite is not a full pass. A full pass exits 0. So a gate is a loop,
not a single command, and the loop is safe to kill at any point - a killed window is recorded as NOT RUN
and the next window picks up from the measurement store.

Run the loop INSIDE the run and poll it there, and stop polling in time to report. Do not leave it
detached and end the run: the sandbox restart between runs kills detached processes, so the loop dies and
only the runner's store survives. Corrected 2026-12-14 after measuring it - a detached loop was still
alive across bash calls and across one run boundary, and was gone after a restart.

One gate per run. A browser gate needs about 22 windows at one ~65s shard each, so it takes three or four
runs; the units gate takes one. Never both in one run, because the expensive one is the one that gets cut.

The window has to fit inside the command cap, and `--window` is what ties them together. `WINDOW` defaults
to 110s, and a call that gives it 110s plus a summary inside a 117s command cap gets killed with its verdict
unprinted - measured 2026-12-14, three windows died that way while reporting nothing. **The rule: `--window`
is the command cap minus 15s.** Under a 117s cap that is `--window 95 --budget 70`, one window per call,
45-85s each; a loop inside one call cannot work because a window may run to its own limit.

```sh
# units: 8 shards, ~455s of work on the 2026-12-14 tree, exits 0 only on a full pass
python3 tools/units.py run --window 95 --budget 70 >> /tmp/units.log 2>&1

# browser: 22 shards, ~1490s of work on the 2026-12-14 tree
python3 tools/units.py run --browser --window 95 --budget 70 >> /tmp/bgate.log 2>&1
```

Both are one window per command, repeated until the run exits 0. The numbers above carry the tree and the
date they were measured on: a fresh tree pays for its measurement first, so the first windows of a tree run
no shards at all, and a number quoted without that is a claim about the runner rather than about the suite.

A browser file that needs more than the 95s measure cap comes back "unmeasurable" every window and the
gate can never close. That is a real defect in the suite, not a slow machine: split the file or make the
slow part cheaper. `test_switch_offer.py` crossed that line on 2026-12-14 when a test grew an 8s stub sleep.

The verdict lines to quote are the runner's own, verbatim:

- `units: 767 passed, 0 failed, 0 skipped across 8 shards on tree-029dcd5fa730 (d5165c9) in 455.4s - the whole suite, every shard, same tree, 767 of 767 tests counted`
- `browser: ... every one of them a registered known red, not a pass`

A partial pass is reported as a partial pass. `--budget` spent with shards left is not a green.

## Push

The remote needs a token that must not sit on disk. The vault hands it out per command and the askpass
script is deleted in the same command that pushes.

Step 1, tools box:

```sh
tools vault write-file --name "GitHub token (abodo-git)" --key username --return-channel telegram --json
tools vault write-file --name "GitHub token (abodo-git)" --key password --return-channel telegram --json
```

Step 2, workspace box, one command, so nothing outlives it:

```sh
cd /home/sandbox/gexo/GexoCreator && set -o pipefail && cat > /tmp/askpass.sh <<'SH'
#!/bin/sh
case "$1" in
  *Username*) cat /home/sandbox/.vault/github-token-abodo-git-replacement-9ad183/username ;;
  *Password*) cat /home/sandbox/.vault/github-token-abodo-git-replacement-9ad183/password ;;
esac
SH
chmod 700 /tmp/askpass.sh
GIT_ASKPASS=/tmp/askpass.sh GIT_TERMINAL_PROMPT=0 git push origin HEAD:main 2>&1 | tail -2; rc=${PIPESTATUS[0]}; echo "PUSH_RC=$rc"; rm -rf /home/sandbox/.vault /tmp/askpass.sh; git log --oneline origin/main -1
```

No force-push, ever. No probe tags.

## Live state

`/tmp/gexo-state.md` holds the current HEAD, the gate verdicts and the next target. It is the fast copy;
this file is the one that survives.
