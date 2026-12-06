"""Fixtures compartidas para el suite de tests UC3M."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Asegurar que el root del proyecto esté en sys.path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# SPEC-016 D-V6-117: no fixture points at the retired inherited package dataset (removed 2026-12-06).
