"""Shared test fixtures: put the mechanical module on the path, guarantee raw data exists."""
import sys
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1]   # mechanical/
REPO = MODULE.parent                           # repo root
sys.path.insert(0, str(MODULE))

from step1_data_generation import run_generation  # noqa: E402


@pytest.fixture(scope="session")
def raw_dir() -> Path:
    d = REPO / "data" / "machinery_raw"
    if not (d / "machine_registry.csv").exists():
        run_generation.run_all()
    return d


@pytest.fixture(scope="session")
def root_dir() -> Path:
    """Repo root (data/ and mechanical/ live directly under it)."""
    return REPO
