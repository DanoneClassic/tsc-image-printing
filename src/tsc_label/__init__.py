"""Print images and text on TSC label printers (TSPL2 BITMAP).

Layers (dependencies point inwards only):

    interfaces  ->  application  ->  domain
    rendering, transport (infrastructure) implement application.ports
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("tsc-label")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0"
