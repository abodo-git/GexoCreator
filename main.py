"""The entry point `flet build` looks for, and the reason the first build attempt failed without it.

Measured 2026-12-19 on the Windows runner (build run 50484208022, step "flet build windows"):

    main.py not found in the root of Flet app directory. Use --module-name option to specify an entry point
    for your Flet app.

The app has always been started as `python -m gexocreator.ui`, which is a module and not a file at the root, so
the packager found nothing to build. This file is that entry point: it opens the same app, the same way, and
takes the same --web and --port arguments the module takes, so a person can still run it from source and get
exactly what the packaged app runs.
"""
import sys

import flet as ft

from gexocreator.ui.app import main as app_main, run


def main():
    args = sys.argv[1:]
    web = "--web" in args
    kw = {"view": ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP}
    if web:
        kw["port"] = int(args[args.index("--port") + 1]) if "--port" in args else 8550
        if "--host" in args:
            kw["host"] = args[args.index("--host") + 1]
    run(**kw)


if __name__ == "__main__":
    main()
