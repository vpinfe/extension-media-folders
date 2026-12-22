"""Protects: (a) a person's own folder is only read, and offered only once added."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import extensions.media_folders.folders as held
from common import i18n
from common.extensions import reach
from common.extensions.context import ExtensionFiles, ExtensionSources
from common.extensions.media_layouts import ExtensionMediaLayouts

GAME = {"game_id": "taxi", "folder_name": "Taxi (Williams 1988)", "name": "Taxi",
        "vps_id": "", "table_files": ["taxi-v2.vpx"]}


class Config:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, key: str, default: str = "") -> str:
        return self.values.get(key, default)

    def set(self, key: str, value: str) -> None:
        self.values[key] = value


def _context(games: list[dict] | None = None) -> SimpleNamespace:
    files = ExtensionFiles("media_folders", True)
    return SimpleNamespace(
        t=lambda key, **params: i18n.t(f"ext.media_folders.{key}", **params),
        config=Config(), files=files,
        media_layouts=ExtensionMediaLayouts("media_folders", ["fs:read"]),
        sources=ExtensionSources("media_folders", ("games:read",), (reach.LIBRARY,), folders=files),
        games=SimpleNamespace(existing=lambda: games if games is not None else [GAME]))


def _touch(path: Path, size: int = 3) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def _listing(root: Path) -> list[tuple[str, int, int]]:
    return sorted((str(one.relative_to(root)), one.stat().st_size, one.stat().st_mtime_ns)
                  for one in root.rglob("*"))


class FolderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.ctx = _context()
        self.put_first: list[str] = []
        self.ctx.sources = SimpleNamespace(put_first=self.put_first.append)
        self.store = held.Folders(self.ctx)

    def add(self, folder: Path) -> dict:
        layout = self.store.detect(folder)
        self.assertTrue(layout)
        return self.store.add(str(folder), layout)

    def offered(self, kind: str, who: dict | None = None) -> list[dict]:
        return self.store.offers(who or {"game_id": "taxi"}, kind)

    def test_popper_media_is_read_by_the_games_folder_name_and_kind_follows_the_extension(self):
        media = self.root / "POPMedia" / "Visual Pinball X"
        _touch(media / "Wheel" / "Taxi (Williams 1988).png")
        _touch(media / "PlayField" / "Taxi (Williams 1988).png")
        _touch(media / "PlayField" / "Taxi (Williams 1988).mp4", 9)
        _touch(media / "BackGlass" / "Taxi (Williams 1988) 2.png")
        found = self.add(self.root / "POPMedia")
        self.assertEqual(found["layout"], "popper")
        self.assertEqual([one["name_match"] for one in self.offered("wheel")], [False])
        self.assertEqual(len(self.offered("playfield")), 1)
        self.assertEqual([one["bytes"] for one in self.offered("playfield_video")], [9])
        self.assertEqual(self.offered("backglass"), [])

    def test_a_name_other_than_the_folder_name_is_offered_as_a_name_match(self):
        media = self.root / "Media" / "Visual Pinball"
        _touch(media / "Wheel Images" / "Taxi.png")
        _touch(media / "Wheel Images" / "taxi-v2.png")
        _touch(media / "Backglass Images" / "Taxi (Williams 1988).png")
        self.assertEqual(self.add(self.root / "Media")["layout"], "pinballx")
        self.assertEqual(sorted(one["name_match"] for one in self.offered("wheel")),
                         [True, True])
        self.assertEqual([one["name_match"] for one in self.offered("backglass")], [False])

    def test_the_install_folder_reads_the_media_folder_inside_it(self):
        media = self.root / "PinballX" / "Media"
        _touch(media / "Visual Pinball" / "Wheel Images" / "Taxi (Williams 1988).png")
        _touch(media / "Flyer Images" / "Front" / "Taxi (Williams 1988).png")
        self.assertEqual(self.add(self.root / "PinballX")["layout"], "pinballx")
        self.assertEqual(len(self.offered("wheel")), 1)
        self.assertEqual(len(self.offered("flyer")), 1)

    def test_a_link_leading_out_of_the_folder_is_not_offered(self):
        outside = self.root / "elsewhere" / "Taxi (Williams 1988).png"
        _touch(outside)
        wheels = self.root / "Media" / "Visual Pinball" / "Wheel Images"
        wheels.mkdir(parents=True)
        (wheels / "Taxi (Williams 1988).png").symlink_to(outside)
        self.add(self.root / "Media")
        self.assertEqual(self.offered("wheel"), [])

    def test_a_flyer_page_shared_by_every_system_is_read(self):
        _touch(self.root / "Media" / "Visual Pinball" / "Table Images" / "Other.png")
        _touch(self.root / "Media" / "Flyer Images" / "Front" / "Taxi (Williams 1988).jpg")
        self.add(self.root / "Media")
        self.assertEqual(len(self.offered("flyer")), 1)

    def test_a_tables_folder_matches_by_vps_id_when_the_names_differ(self):
        table = self.root / "tables" / "Some Other Folder Name"
        _touch(table / "medias" / "wheel.png")
        _touch(table / "(Backglass) Some Other Folder Name.png")
        (table / "x.info").write_text(json.dumps({"Info": {"VPSId": "abc123"}}), encoding="utf-8")
        self.assertEqual(self.add(self.root / "tables")["layout"], "tables")
        self.assertEqual(self.offered("wheel"), [])
        who = {"game_id": "taxi", "vps_id": "abc123"}
        self.assertEqual(len(self.offered("wheel", who)), 1)
        self.assertEqual(len(self.offered("backglass", who)), 1)
        self.assertFalse(self.offered("wheel", who)[0]["name_match"])

    def test_a_plain_folder_reads_a_kind_word_after_the_name(self):
        _touch(self.root / "art" / "Taxi (Williams 1988) - wheel.png")
        _touch(self.root / "art" / "Taxi (Williams 1988)_backglass.mp4")
        _touch(self.root / "art" / "notes.txt")
        self.assertEqual(self.add(self.root / "art")["layout"], "plain")
        self.assertEqual(len(self.offered("wheel")), 1)
        self.assertEqual(len(self.offered("backglass_video")), 1)

    def test_a_folder_with_nothing_to_read_is_not_a_layout(self):
        _touch(self.root / "empty" / "readme.txt")
        self.assertEqual(self.store.detect(self.root / "empty"), "")

    def test_nothing_in_the_folder_is_changed_by_reading_it(self):
        media = self.root / "POPMedia" / "VPX"
        _touch(media / "Wheel" / "Taxi (Williams 1988).png")
        before = _listing(self.root)
        self.add(self.root / "POPMedia")
        self.offered("wheel")
        self.store.refresh(now=True)
        self.assertEqual(_listing(self.root), before)

    def test_an_offer_carries_a_key_and_never_a_path(self):
        _touch(self.root / "POPMedia" / "VPX" / "Wheel" / "Taxi (Williams 1988).png")
        self.add(self.root / "POPMedia")
        offer = self.offered("wheel")[0]
        self.assertNotIn("url", offer)
        self.assertFalse([one for one in offer.values() if str(self.root) in str(one)])
        self.assertTrue(Path(str(self.store.files(offer["index_key"]))).is_file())

    def test_a_key_that_was_never_offered_names_no_file(self):
        _touch(self.root / "POPMedia" / "VPX" / "Wheel" / "Taxi (Williams 1988).png")
        self.add(self.root / "POPMedia")
        self.assertIsNone(self.store.files("nobody.0123456789abcdef"))
        self.assertIsNone(self.store.files("../../etc/passwd"))

    def test_a_removed_folder_offers_nothing_and_its_keys_stop_working(self):
        found = self._one_wheel()
        key = self.offered("wheel")[0]["index_key"]
        self.assertEqual(self.store.remove([found["id"]]), 1)
        self.assertEqual(self.offered("wheel"), [])
        self.assertIsNone(self.store.files(key))
        self.assertEqual(self.store.state(), "no_folders")

    def test_undo_puts_a_removed_folder_back_where_it_was(self):
        first = self._one_wheel()
        _touch(self.root / "more" / "Taxi (Williams 1988) - wheel.png")
        second = self.add(self.root / "more")
        self.store.remove([first["id"]])
        self.store.put_back([first["id"]])
        self.assertEqual([one["id"] for one in self.store.rows()],
                         [first["id"], second["id"]])
        self.assertEqual(len(self.offered("wheel")), 2)

    def test_two_removals_undone_oldest_first_keep_their_order(self):
        first = self._one_wheel()
        for name in ("more", "last"):
            _touch(self.root / name / "Taxi (Williams 1988) - wheel.png")
        second, third = self.add(self.root / "more"), self.add(self.root / "last")
        self.store.remove([first["id"]])
        self.store.remove([second["id"]])
        self.store.put_back([first["id"]])
        self.store.put_back([second["id"]])
        self.assertEqual([one["id"] for one in self.store.rows()],
                         [first["id"], second["id"], third["id"]])

    def test_state_follows_the_folders(self):
        self.assertEqual(self.store.state(), "no_folders")
        self._one_wheel()
        self.assertEqual(self.store.state(), "ready")
        shutil.rmtree(self.root / "POPMedia")
        self.assertEqual(self.store.state(), "folder_not_found")
        self.assertEqual(self.offered("wheel"), [])
        self.assertEqual(self.store.rows()[0]["state"], "missing")

    def test_one_missing_folder_of_two_is_reported_and_the_other_still_offers(self):
        self._one_wheel()
        _touch(self.root / "more" / "Taxi (Williams 1988) - wheel.png")
        self.add(self.root / "more")
        shutil.rmtree(self.root / "POPMedia")
        self.assertEqual(self.store.state(), "some_folders_missing")
        self.assertEqual(len(self.offered("wheel")), 1)

    def test_only_the_first_folder_puts_the_source_first(self):
        self._one_wheel()
        _touch(self.root / "more" / "Taxi (Williams 1988) - wheel.png")
        self.add(self.root / "more")
        self.assertEqual(self.put_first, [held.SOURCE])

    def _one_wheel(self) -> dict:
        _touch(self.root / "POPMedia" / "VPX" / "Wheel" / "Taxi (Williams 1988).png")
        return self.add(self.root / "POPMedia")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    unittest.main()
