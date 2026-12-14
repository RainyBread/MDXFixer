"""Shared paths for the MONOKAKIDO collection scripts.

These scripts operate on the dictionary collection that contains this
repository; they are kept as examples for the one-off 109-dictionary run.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTOOLS = os.path.dirname(os.path.dirname(HERE))
MOOPOINT = os.path.dirname(FIXTOOLS)
FIXED_ALL = os.path.join(MOOPOINT, "_fixed_all")
FIXED_PILOT = os.path.join(MOOPOINT, "_fixed_pilot")
SURVEY = os.path.join(FIXTOOLS, "out", "survey.csv")

# Make the mdxfix package importable when scripts are run directly.
if FIXTOOLS not in sys.path:
    sys.path.insert(0, FIXTOOLS)
