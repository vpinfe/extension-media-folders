"""Media Folders: media you already keep in folders, as a source for what a game is missing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common.extensions.contract import PROTECTED

from . import folders as held
from . import layouts


def register(ctx: Any) -> None:
    store = held.Folders(ctx)
    store.declare()

    class AddFolder:
        def ask(self, step: str = "") -> dict:
            return {"help": ctx.t("action.add.help"),
                    "fields": [{"key": "path", "type": "path", "wants": "dir",
                                "label": ctx.t("action.add.path")}],
                    "confirm": ctx.t("action.add.confirm")}

        def check(self, values: dict) -> dict:
            wanted = str(values.get("path") or "").strip()
            if not wanted:
                return {"ready": False, "reason": ctx.t("action.add.no_path")}
            folder = Path(wanted).expanduser()
            if not folder.is_dir():
                return {"ready": False, "reason": ctx.t("action.add.not_found")}
            if store.known(wanted):
                return {"ready": False, "reason": ctx.t("action.add.known")}
            layout = store.detect(folder)
            if not layout:
                return {"ready": False, "reason": ctx.t("action.add.nothing")}
            return {"ready": True,
                    "summary": [[ctx.t("action.add.folder"), str(folder)],
                                [ctx.t("action.add.layout"), ctx.t(f"layout.{layout}")]],
                    "notes": [ctx.t("action.add.copies")]}

        def run(self, values: dict) -> str:
            wanted = str(values.get("path") or "").strip()
            folder = Path(wanted).expanduser()
            layout = store.detect(folder) if folder.is_dir() and not store.known(wanted) else ""
            if not layout:
                return ctx.t("action.add.nothing")
            added = store.add(wanted, layout)
            games = next((one for one in store.rows() if one["id"] == added["id"]), {})
            return ctx.t("action.add.done", what=games.get("what", ""))

    def remove(rows: list[dict]) -> str:
        count = store.remove([str(one["id"]) for one in rows])
        return ctx.t("verb.remove.done_one" if count == 1 else "verb.remove.done_other",
                     count=count)

    def refresh_now() -> str:
        store.refresh(now=True)
        return ctx.t("act.refresh.done")

    ctx.ui.action("add", AddFolder(), icon="folder", tier=PROTECTED)
    ctx.ui.list(
        held.LIST, store.rows, area="library", icon="folder", tier=PROTECTED,
        columns=[{"field": "name", "under": ["path"], "identifier": True},
                 {"field": "what"},
                 {"field": "state", "kind": "state", "states": {"missing": {"tier": "warn"}}}],
        verbs=[{"key": "remove", "run": remove, "danger": True}],
        acts={"refresh": refresh_now},
        add="add")
    ctx.sources.contribute(
        held.SOURCE, ctx.t("source"), layouts.KINDS_SERVED,
        offers=store.offers, files=store.files, refresh=store.refresh, state=store.state,
        by_name=True, newer=False, roles=["fill"],
        automatic=[["automatic", "get_media_for_new_games"]],
        sends=ctx.t("sends"))
