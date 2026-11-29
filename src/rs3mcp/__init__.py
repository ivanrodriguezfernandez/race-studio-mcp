"""Tools for reading AiM Race Studio 3 configurations."""

from importlib.metadata import PackageNotFoundError, version

from .config import Config

try:
    __version__ = version("rs3mcp")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0+unknown"

__all__ = ["Config", "__version__"]
