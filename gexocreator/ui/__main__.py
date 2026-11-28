import sys
from .app import run
run(view=__import__("flet").AppView.WEB_BROWSER if "--web" in sys.argv else __import__("flet").AppView.FLET_APP)
