#!/usr/bin/env python3
"""Runs a command, and all that it starts, without huge pages: nothp.py COMMAND ARGS...

glibc asks for a huge page for the heap of each thread, so that ripgrep peaks at 14 or 30 MiB, whether the kernel has one
to give at that moment or not. Without them it is at its best in every run.
"""

import ctypes
import os
import sys

PR_SET_THP_DISABLE = 41
assert ctypes.CDLL(None).prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0) == 0
os.execvp(sys.argv[1], sys.argv[1:])
