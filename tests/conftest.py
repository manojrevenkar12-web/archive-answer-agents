import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aaa.lab.study import world_for  # noqa: E402


@pytest.fixture(scope="session")
def dev():
    return world_for("dev", 1)


@pytest.fixture(scope="session")
def held():
    return world_for("heldout", 101)
