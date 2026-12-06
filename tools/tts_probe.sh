#!/bin/sh
set -eu
: "${GEXO_KEY_FILE:?point GEXO_KEY_FILE at the decrypted key file}"
trap 'rm -f "$GEXO_KEY_FILE"' EXIT INT TERM
python "$(dirname "$0")/tts_probe.py" --key-file "$GEXO_KEY_FILE" "$@"
