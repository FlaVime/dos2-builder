"""Shim: the reader lives in the app package so the .exe can use it too."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dos2builder.lspk import Pak, PakEntry  # noqa: E402,F401
