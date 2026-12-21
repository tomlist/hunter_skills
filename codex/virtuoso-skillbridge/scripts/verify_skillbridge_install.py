"""Verify that the vendored skillbridge package can be imported on the server."""
import sys

sys.path.insert(0, ".")
import skillbridge  # noqa: E402

try:
    from skillbridge.version import __version__ as version
except Exception:  # noqa: BLE001
    version = "unknown"

print("skillbridge import OK, version:", version)
