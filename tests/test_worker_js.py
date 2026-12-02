"""server/worker.js parses. Node is not needed: esprima (pure Python) reads ES2017 modules, so the Worker
keeps to that syntax (no ?. or catch without a binding)."""
import os

import pytest

esprima = pytest.importorskip("esprima", reason="pip install -r requirements.txt")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_worker_syntax():
    with open(os.path.join(ROOT, "server", "worker.js"), encoding="utf-8") as f:
        esprima.parseModule(f.read())
