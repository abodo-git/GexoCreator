#!/bin/sh
# The key exists only inside this command: the caller points GEXO_KEY_FILE at the vault's decrypted
# file, and this script deletes it on the way out, whether the run succeeded, failed or was interrupted.
set -eu
: "${GEXO_KEY_FILE:?point GEXO_KEY_FILE at the decrypted key file}"
trap 'rm -f "$GEXO_KEY_FILE"' EXIT INT TERM
python "$(dirname "$0")/live_usage_check.py" --key-file "$GEXO_KEY_FILE" "$@"
