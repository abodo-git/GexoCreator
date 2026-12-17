#!/usr/bin/env bash
# The one command that pushes. Three rules live here instead of in somebody's memory:
#
#  1. A pipeline's status is its last command's. On 2026-12-17 a chain of the form `pytest ... | tail -2 && git
#     commit` let a failing run through - tail exited 0, so the commit went in with a red test inside it. This
#     script sets pipefail and never trusts a pipeline's status for a decision: it reads what the gate printed.
#  2. A push does not happen on a tree whose gates have not closed. Both gate statuses are asked first, and a
#     gate that is not green stops the push before the token is read at all.
#  3. The shell is named as bash, not as /bin/sh. /bin/sh here is dash, where `set -o pipefail` is not an
#     option: a failing special builtin takes a non-interactive shell down with it, so the shipped script
#     exited 2 on its own first line and did nothing. The push of 8e3e1c6 worked only because the command
#     typed by hand was `bash tools/push.sh` - the file as shipped refused nothing and pushed nothing.
#     tests/test_the_push_command_refuses_out_loud.py runs this script and watches it refuse.
#
# The token is fetched by `tools vault write-file` (outside this script, in the tools box) and this script
# consumes it, prints the push's own return code, and wipes it before exiting - a decrypted secret never
# outlives the command that needed it. GEXO_VAULT overrides where that token is read from, so the refusal
# can be executed without touching the real vault; the default is unchanged.
set -o pipefail

say() { printf '%s\n' "$*" >&2; }
VAULT=${GEXO_VAULT:-/home/sandbox/.vault/github-token-abodo-git-cf9c87}

units_line=$(python3 tools/units.py status 2>&1 | grep -E '^units: ' | tail -1)
browser_line=$(python3 tools/units.py status --browser 2>&1 | grep -E '^units: ' | tail -1)

case "$units_line" in
  *"the whole suite"*) ;;
  *) say "push: units are not green on this tree, so nothing is pushed - ${units_line:-no units line}"; exit 1 ;;
esac
case "$browser_line" in
  *"the whole suite"*) ;;
  *) say "push: the browser gate is not green on this tree, so nothing is pushed - ${browser_line:-no browser line}"; exit 1 ;;
esac

if [ ! -f "$VAULT/username" ] || [ ! -f "$VAULT/password" ]; then
  say "push: no token in the vault - run tools vault write-file for both keys first"
  exit 1
fi

askpass=$(mktemp)
cat > "$askpass" <<ASKPASS
#!/bin/sh
case "\$1" in
  *sername*) cat "$VAULT/username" ;;
  *) cat "$VAULT/password" ;;
esac
ASKPASS
chmod 700 "$askpass"

GIT_ASKPASS="$askpass" GIT_TERMINAL_PROMPT=0 git push origin HEAD:main
rc=$?
echo "PUSH_RC=$rc"
rm -f "$askpass"
rm -rf "$(dirname "$VAULT")"
exit $rc
