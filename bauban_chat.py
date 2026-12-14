#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI compatibility entry point; core logic is in core.py."""
import sys
import core as _core
from core import *

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.exit(_core.selftest())
    _core.main()
