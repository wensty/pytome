"""Isolated runtime data and small, explicit recipe fixtures for the test suite."""
import atexit
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Set these before importing pytome: several modules build workbook-derived caches.
_runtime = tempfile.TemporaryDirectory(prefix="pytome-tests-")
_environment = patch.dict(os.environ, {
    "LOCALAPPDATA": _runtime.name,
    "XDG_DATA_HOME": _runtime.name,
    "QT_QPA_PLATFORM": "offscreen",
})
_environment.start()
atexit.register(_environment.stop)
atexit.register(_runtime.cleanup)

from pytome.effects import PotionBases
from pytome.recipes import EffectTierList, IngredientNumList, Recipe, SaltGrainList


def recipe(*, effects=None, ingredients=None, salts=None, base=PotionBases.Water, hidden=False):
    return Recipe(
        base,
        EffectTierList.from_name(**(effects if effects is not None else {"Healing": 3})),
        IngredientNumList.from_name(**(ingredients if ingredients is not None else {"Lifeleaf": 1})),
        SaltGrainList.from_name(**(salts or {})),
        hidden=hidden,
    )


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="pytome-db-")
        self.addCleanup(self.directory.cleanup)
        self.db = Path(self.directory.name) / "tome.sqlite3"
