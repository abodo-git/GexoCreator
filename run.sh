#!/bin/sh
# Start GexoCreator on Linux or macOS: ./run.sh  (or ./run.sh --web for the browser)
cd "$(dirname "$0")" || exit 1
python3 -m pip install --quiet --upgrade -r requirements.txt
python3 -m gexocreator.ui "$@"
