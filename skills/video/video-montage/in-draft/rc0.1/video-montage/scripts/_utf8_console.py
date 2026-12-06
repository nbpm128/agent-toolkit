# From video-use (MIT, Copyright (c) 2026 Browser Use; see LICENSE-video-use.txt). Kept close to upstream.
"""LOCAL PATCH: print UTF-8 on any console.

Windows consoles default to cp1251/cp866, and the helpers print arrows and Cyrillic file names, which
then crash with UnicodeEncodeError. Every helper imports this module first.
"""
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
