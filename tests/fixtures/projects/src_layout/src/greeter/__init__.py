"""A synthetic package kept under src/, which only an install or PYTHONPATH makes importable."""

import os


def greeting(name):
    if os.environ.get("OW_GREETING_STYLE") == "loud":
        return f"HELLO {name.upper()}!"
    return f"Hello {name}"
