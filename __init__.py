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

    def chosen(values: dict) -> str:
        return str(values.get("path") or "").strip()

    def changed_id(values: dict) -> str:
        return str(next(iter(values.get("rows") or []), ""))

    def looked(values: dict, changing: str = "") -> dict:
        wanted = chosen(values)
        if not wanted:
            return {"ready": False}
        folder = Path(wanted).expanduser()
        if not folder.is_dir():
            return {"ready": False, "reason": ctx.t("action.add.not_found")}
        same = store.is_at(changing, wanted)
        if store.known(wanted) and not same:
            return {"ready": False, "reason": ctx.t("action.add.known")}
        layout = store.detect(folder)
        if not layout:
            return {"ready": False, "reason": ctx.t("action.add.nothing")}
        return {"ready": not same, "notes": [store.preview(wanted, layout)]}

    def asked(confirm: str, path: str = "") -> dict:
        return {"fields": [{"key": "path", "type": "path", "wants": "dir",
                            "label": ctx.t("action.add.path"), "value": path}],
                "confirm": ctx.t(confirm), "live": True, "ready": False}

    class AddFolder:
        def ask(self, step: str = "") -> dict:
            return asked("action.add.confirm")

        def check(self, values: dict) -> dict:
            return looked(values)

        def run(self, values: dict) -> str:
            found = looked(values)
            if not found["ready"]:
                return found.get("reason", "")
            wanted = chosen(values)
            added = store.add(wanted, store.detect(Path(wanted).expanduser()))
            return ctx.t("action.add.done", path=added["path"])

    class ChangeFolder:
        def ask(self, step: str = "", rows: list[str] | None = None) -> dict:
            held = {one["id"]: one["path"] for one in store.held()}
            return asked("action.change.confirm",
                         held.get(changed_id({"rows": rows}), ""))

        def check(self, values: dict) -> dict:
            return looked(values, changed_id(values))

        def run(self, values: dict) -> str:
            found = looked(values, changed_id(values))
            if not found["ready"]:
                return found.get("reason", "")
            wanted = chosen(values)
            store.change(changed_id(values), wanted,
                         store.detect(Path(wanted).expanduser()))
            return ""

    def remove(rows: list[dict]) -> str:
        count = store.remove([str(one["id"]) for one in rows])
        if count == 1 and len(rows) == 1:
            return ctx.t("verb.remove.done_one", path=rows[0]["path"])
        return ctx.t("verb.remove.done_other", count=count)

    def refresh_now() -> str:
        store.refresh(now=True)
        return ctx.t("act.refresh.done")

    ctx.ui.action("add", AddFolder(), icon="folder", tier=PROTECTED)
    ctx.ui.action("change", ChangeFolder(), icon="folder", tier=PROTECTED)
    ctx.ui.list(
        held.LIST, store.rows, area="panel", tier=PROTECTED,
        columns=[{"field": "path", "kind": "path", "under": ["what"], "identifier": True},
                 {"field": "state", "kind": "state", "states": {"missing": {"tier": "warn"}}}],
        verbs=[{"key": "change", "action": "change", "one": True},
               {"key": "remove", "run": remove, "danger": True, "undo": store.put_back}],
        acts={"refresh": refresh_now},
        order=store.reorder,
        add="add")
    ctx.sources.contribute(
        held.SOURCE, ctx.t("source"), layouts.KINDS_SERVED,
        offers=store.offers, files=store.files, refresh=store.refresh, state=store.state,
        by_name=True, newer=False, roles=["fill"],
        automatic=[["automatic", "get_media_for_new_games"]],
        sends=ctx.t("sends"))
