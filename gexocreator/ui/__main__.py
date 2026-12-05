"""`python -m gexocreator.ui` opens the desktop window; add --web to serve it in a browser.

--web takes an optional --port (default 8550), so the address is the same every time and a phone on
the same network can reach it.
"""
import sys

import flet as ft

from .app import run

args = sys.argv[1:]
web = "--web" in args
kw = {"view": ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP}
if web:
    kw["port"] = int(args[args.index("--port") + 1]) if "--port" in args else 8550
    if "--host" in args:
        kw["host"] = args[args.index("--host") + 1]
run(**kw)
