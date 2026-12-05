@echo off
rem Double-click this to start GexoCreator on Windows.
python -m pip install --quiet --upgrade -r requirements.txt
python -m gexocreator.ui
pause
