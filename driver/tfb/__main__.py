import os
import signal

from .cli import app

if os.name == "nt":  # the app window's Stop sends Ctrl+Break: let go of every button, as Ctrl+C does
    signal.signal(signal.SIGBREAK, signal.default_int_handler)

app(prog_name="tfb")
