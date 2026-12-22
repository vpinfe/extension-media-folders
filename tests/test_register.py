"""Protects: (a) adding or removing a folder is held to the Owner's Confirm."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

import extensions.media_folders as extension
from common.extensions import contract
from common.online import sources
from tests.support.sources import only

from .test_folders import _context


class RegisterTests(unittest.TestCase):
    def test_the_folder_list_and_its_add_and_remove_are_protected(self) -> None:
        recorded: dict = {"actions": [], "lists": []}
        ctx = _context()
        ctx.ui = SimpleNamespace(
            action=lambda key, dialog, **kw: recorded["actions"].append((key, kw)),
            list=lambda key, rows, **kw: recorded["lists"].append((key, kw)))
        with only():
            extension.register(ctx)
            source = sources.get("media_folders.folders")
        assert source is not None
        self.assertEqual({key: kw["tier"] for key, kw in recorded["actions"]},
                         {"add": contract.PROTECTED, "change": contract.PROTECTED})
        key, shown = recorded["lists"][0]
        self.assertEqual(shown["tier"], contract.PROTECTED)
        self.assertEqual(shown["add"], "add")
        removing = next(one for one in shown["verbs"] if one["key"] == "remove")
        self.assertTrue(removing["danger"])
        self.assertIsNotNone(source.files)
        self.assertEqual(source.status(), "no_folders")
        self.assertFalse(source.newer)
        self.assertTrue(source.by_name)


if __name__ == "__main__":
    unittest.main()
