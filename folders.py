"""The folders a person keeps media in, the index built from them, and what it offers."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

from . import layouts

logger = logging.getLogger("vpinfe.ext.media_folders.folders")

LIST = "folders"
SOURCE = "folders"
STALE_AFTER = 24 * 60 * 60
CONFIG_KEY = "folders"
GAMES_CACHE_FOR = 60.0


def _id_of(path: str) -> str:
    return hashlib.sha1(path.encode("utf-8", "surrogatepass")).hexdigest()[:8]


class Folders:
    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx
        self._lock = threading.RLock()
        self._building = threading.Lock()
        self._built: dict[str, tuple[layouts.Scan, float]] = {}
        self._games: dict[str, dict] = {}
        self._games_at = 0.0
        # What was taken off the list since this started, and where it stood, for Undo.
        self._removed: dict[str, tuple[list[str], dict[str, str]]] = {}

    def held(self) -> list[dict[str, str]]:
        try:
            found = json.loads(self._ctx.config.get(CONFIG_KEY, "") or "[]")
        except ValueError:
            return []
        return [one for one in found if isinstance(one, dict) and one.get("path")] \
            if isinstance(found, list) else []

    def _save(self, held: list[dict[str, str]]) -> None:
        self._ctx.config.set(CONFIG_KEY, json.dumps(held))
        self._ctx.files.set_roots([one["path"] for one in held])

    def declare(self) -> None:
        self._ctx.files.set_roots([one["path"] for one in self.held()])

    def roots(self) -> list[str]:
        return [one["path"] for one in self.held() if Path(one["path"]).is_dir()]

    def detect(self, folder: Path) -> str:
        media = self._ctx.media_layouts
        return layouts.detect(folder, media.holds_popper_media, media.kinds(layouts.PINBALLX))

    def _read(self, folder: dict[str, str]) -> layouts.Scan:
        media = self._ctx.media_layouts
        return layouts.read(Path(folder["path"]), folder["layout"], folder["id"],
                            media.popper_folders, media.holds_popper_media,
                            media.kinds(layouts.PINBALLX),
                            media.kinds(layouts.POPPER))

    def build(self, folder: dict[str, str]) -> bool:
        """Read the folder into the index; whether what it holds changed."""
        scan = self._read(folder)
        with self._lock:
            before = self._built.get(folder["id"])
            self._built[folder["id"]] = (scan, time.time())
        return before is None or set(before[0].paths) != set(scan.paths)

    def _scan_of(self, folder: dict[str, str]) -> layouts.Scan | None:
        if not Path(folder["path"]).is_dir():
            return None
        with self._building:
            with self._lock:
                held = self._built.get(folder["id"])
            if held is None:
                self.build(folder)
                with self._lock:
                    held = self._built.get(folder["id"])
        return held[0] if held else None

    def refresh(self, _config: Any = None, *, now: bool = False) -> bool:
        changed = False
        for folder in self.held():
            if not Path(folder["path"]).is_dir():
                continue
            with self._lock:
                held = self._built.get(folder["id"])
            if now or held is None or time.time() - held[1] > STALE_AFTER:
                try:
                    changed = self.build(folder) or changed
                except OSError:
                    logger.warning("Could not read a folder", exc_info=True)
        return changed

    def state(self) -> str:
        held = self.held()
        if not held:
            return "no_folders"
        there = [Path(one["path"]).is_dir() for one in held]
        if all(there):
            return "ready"
        return "some_folders_missing" if any(there) else "folder_not_found"

    def _folder(self, path: str, layout: str) -> dict[str, str]:
        resolved = str(Path(path).expanduser().resolve())
        return {"id": _id_of(resolved), "path": resolved, "layout": layout}

    def add(self, path: str, layout: str) -> dict[str, str]:
        held = self.held()
        folder = self._folder(path, layout)
        self._save([*held, folder])
        self.build(folder)
        if not held:
            self._ctx.sources.put_first(SOURCE)
        return folder

    def change(self, folder_id: str, path: str, layout: str) -> None:
        """Point a listed folder somewhere else, keeping its place in the list."""
        folder = self._folder(path, layout)
        self._save([folder if one["id"] == folder_id else one for one in self.held()])
        with self._lock:
            self._built.pop(folder_id, None)
        self.build(folder)

    def reorder(self, ids: list[str]) -> None:
        held = {one["id"]: one for one in self.held()}
        self._save([held[one] for one in ids if one in held])

    def remove(self, ids: list[str]) -> int:
        held = self.held()
        order = [one["id"] for one in held]
        self._removed.update({one["id"]: (order[at + 1:], one)
                              for at, one in enumerate(held) if one["id"] in ids})
        kept = [one for one in held if one["id"] not in ids]
        self._save(kept)
        with self._lock:
            for one in ids:
                self._built.pop(one, None)
        return len(held) - len(kept)

    def put_back(self, ids: list[str]) -> None:
        """Return removed folders, each ahead of the ones it was ahead of."""
        held = self.held()
        taken = sorted((self._removed.pop(one) for one in ids if one in self._removed),
                       key=lambda each: len(each[0]))
        for after, folder in taken:
            listed = [one["id"] for one in held]
            if folder["id"] not in listed:
                held.insert(min((listed.index(one) for one in after if one in listed),
                                default=len(listed)), folder)
        self._save(held)

    def known(self, path: str) -> bool:
        resolved = str(Path(path).expanduser().resolve())
        return any(one["path"] == resolved for one in self.held())

    def is_at(self, folder_id: str, path: str) -> bool:
        """Whether the listed folder `folder_id` is the one at `path`."""
        resolved = str(Path(path).expanduser().resolve())
        return any(one["id"] == folder_id and one["path"] == resolved for one in self.held())

    def described(self, layout: str, games: int | None = None) -> str:
        label = self._ctx.t(f"layout.{layout}")
        if games is None:
            return label
        return self._ctx.t("found_one" if games == 1 else "found_other",
                           layout=label, count=games)

    def preview(self, path: str, layout: str) -> str:
        """What a folder that is not yet listed holds."""
        return self.described(layout, self._read(self._folder(path, layout)).games())

    def rows(self) -> list[dict[str, Any]]:
        out = []
        for folder in self.held():
            scan = self._scan_of(folder)
            out.append({"id": folder["id"], "path": folder["path"],
                        "what": self.described(folder["layout"],
                                               None if scan is None else scan.games()),
                        "state": "" if Path(folder["path"]).is_dir() else "missing"})
        return out

    def _game(self, who: dict) -> dict | None:
        wanted = str(who.get("game_id") or "")
        if not wanted:
            return None
        with self._lock:
            if wanted not in self._games or time.time() - self._games_at > GAMES_CACHE_FOR:
                self._games = {str(one.get("game_id") or ""): one
                               for one in self._ctx.games.existing()}
                self._games_at = time.time()
            return self._games.get(wanted)

    def offers(self, who: dict, kind: str) -> list[dict[str, Any]]:
        if kind not in layouts.KINDS_SERVED:
            return []
        game = self._game(who) or {}
        vps = str(who.get("vps_id") or game.get("vps_id") or "").strip()
        exact = layouts.names_of(str(game.get("folder_name") or ""))
        others: set[str] = set()
        for name in (str(game.get("name") or ""), str(who.get("name") or "")):
            others |= layouts.names_of(name)
        for table in game.get("table_files") or []:
            others |= layouts.names_of(Path(str(table)).stem)
        others -= exact
        out: list[dict[str, Any]] = []
        for folder in self.held():
            scan = self._scan_of(folder)
            if scan is None:
                continue
            label = Path(folder["path"]).name
            sure = [item for name in exact for item in scan.by_name.get(name, [])]
            if vps:
                sure += scan.by_vps.get(vps, [])
            loose = [item for name in others for item in scan.by_name.get(name, [])]
            seen: set[str] = set()
            for items, by_name in ((sure, False), (loose, True)):
                for item in items:
                    if item.kind != kind or item.key in seen:
                        continue
                    seen.add(item.key)
                    out.append({"index_key": item.key, "name": item.name,
                                "bytes": item.size, "version": item.key, "label": label,
                                "name_match": by_name})
        return out

    def files(self, key: str) -> str | None:
        owner = key.split(".", 1)[0]
        with self._lock:
            held = self._built.get(owner)
        if held is None:
            return None
        return held[0].paths.get(key)
