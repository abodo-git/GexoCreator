#!/bin/sh
# The one command that pushes. Two rules live here instead of in somebody's memory:
#
#  1. A pipeline's status is its last command's. On 2026-12-17 a chain of the form `pytest ... | tail -2 && git
#     commit` let a failing run through - tail exited 0, so the commit went in with a red test inside it. This
#     script sets pipefail and never trusts a pipeline's status for a decision: it reads what the gate printed.
#  2. A push does not happen on a tree whose gates have not closed. Both gate statuses are asked first, and a
#     gate that is not green stops the push before the token is read at all.
#
# The token is fetched by `tools vault write-file` (outside this script, in the tools box) and this script
# consumes it, prints the push's own return code, and wipes it before exiting - a decrypted secret never
# outlives the command that needed it.
set -o pipefail

say() { printf '%s\n' "$*" >&2; }
VAULT=/home/sandbox/.vault/github-token-abodo-git-cf9c87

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
cat > "$askpass" <<'ASKPASS'
#!/bin/sh
case "$1" in
  *sername*) cat /home/sandbox/.vault/github-token-abodo-git-cf9c87/username ;;
  *) cat /home/sandbox/.vault/github-token-abodo-git-cf9c87/password ;;
esac
ASKPASS
chmod 700 "$askpass"

GIT_ASKPASS="$askpass" GIT_TERMINAL_PROMPT=0 git push origin HEAD:main
rc=$?
echo "PUSH_RC=$rc"
rm -f "$askpass"
rm -rf /home/sandbox/.vault
exit $rc
