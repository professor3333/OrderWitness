"""Recording what pytest actually ran.

The plugin in ``guest/`` runs inside the project under test and has no
dependencies. Only its directory is ever put on the guest's ``PYTHONPATH``, so
no other controller module can shadow a project module there.
"""

from pathlib import Path

PLUGIN_MODULE = "ow_recorder"
GUEST_PLUGIN_DIR = Path(__file__).resolve().parent / "guest"

__all__ = ["GUEST_PLUGIN_DIR", "PLUGIN_MODULE"]
