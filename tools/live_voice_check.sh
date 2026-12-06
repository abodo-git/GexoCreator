#!/bin/sh
# One command for the real-voice check. The key exists only inside this command: the caller points
# GEXO_KEY_FILE at the vault's decrypted file, and this script deletes it on the way out, whether the run
# succeeded, failed or was interrupted. Nothing here prints the key or copies it anywhere.
set -eu
: "${GEXO_KEY_FILE:?point GEXO_KEY_FILE at the decrypted key file}"
cleanup() { rm -f "$GEXO_KEY_FILE"; }
trap cleanup EXIT INT TERM
python "$(dirname "$0")/live_voice_check.py" --key-file "$GEXO_KEY_FILE" "$@"
