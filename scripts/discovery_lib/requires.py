"""Refuse an interpreter older than the plugin supports, with a message instead of a traceback.

Skills run the CLIs with whatever `python3` the user has. The floor is 3.9 because that is what
stock macOS ships, and the plugin's users are mostly on it. This module is imported before any
other discovery_lib module, so it must parse and run on 3.6+: no `|` unions, no
`from __future__ import annotations` (3.7+), no f-string features newer than 3.6.
"""
import sys


def require_python(min_version=(3, 9)):
    if tuple(sys.version_info[:2]) >= tuple(min_version):
        return
    sys.stderr.write(
        "product-discovery needs Python %d.%d or newer; this is %d.%d. "
        "Install one from python.org or with Homebrew (brew install python@3.12).\n"
        % (min_version[0], min_version[1], sys.version_info[0], sys.version_info[1]))
    sys.exit(2)
