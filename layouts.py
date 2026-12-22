"""Reading a folder of someone's media into an index: what each file is and whose it is.

Nothing here opens a file but a table folder's small `.info`, and nothing writes.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

POPPER = "popper"
PINBALLX = "pinballx"
TABLES = "tables"
PLAIN = "plain"

IMAGE = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".apng"})
VIDEO = frozenset({".mp4", ".webm", ".f4v"})
AUDIO = frozenset({".mp3", ".ogg"})

# A word a person or a layout uses for a kind, against the kind of a still or an audio file
# and the kind of a video.  Popper files both of a pair in one folder, so the extension
# decides which.
PAIRS: dict[str, tuple[str, str | None]] = {
    "backglass": ("backglass", "backglass_video"), "bg": ("backglass", "backglass_video"),
    "scoreview": ("scoreview", "scoreview_video"), "dmd": ("scoreview", "scoreview_video"),
    "playfield": ("playfield", "playfield_video"), "table": ("playfield", "playfield_video"),
    "fss": ("playfield_fss", "playfield_fss_video"),
    "desktop": ("playfield_desktop", "playfield_desktop_video"),
    "wheel": ("wheel", None),
    "cabinet": ("cab", None), "cab": ("cab", None),
    "realdmd": ("real_dmd", "real_dmd_video"),
    "realcolordmd": ("real_dmd_color", "real_dmd_color_video"),
    "realdmd-color": ("real_dmd_color", "real_dmd_color_video"),
    "fulldmd": ("full_dmd", "full_dmd_video"),
    "flyer": ("flyer", None), "gameinfo": ("flyer", None),
    "instructioncard": ("instruction_card", None), "rulecard": ("instruction_card", None),
    "gamehelp": ("instruction_card", None),
    "topper": ("topper", "topper_video"),
    "loading": ("loading_image", "loading"),
    "audio": ("audio", None), "audiolaunch": ("audio_launch", None),
    "logo": ("logo", None),
}

KINDS_SERVED = tuple(sorted({kind for pair in PAIRS.values() for kind in pair if kind}))

_BY_KIND: dict[str, tuple[str, str | None]] = {}
for _pair in PAIRS.values():
    for _kind in _pair:
        if _kind:
            _BY_KIND.setdefault(_kind, _pair)

_HOUSEKEEPING = ("@eadir", ".ds_store", "thumbs.db", "$recycle.bin", "system volume information")
_BACKUP = re.compile(r"\.old\[\d+\]$", re.IGNORECASE)
_NOT_IN_A_FILE_NAME = str.maketrans("", "", '<>:"/\\|?*')
_WORD = re.compile(r"^(?P<name>.+?)[\s_-]+(?P<word>[A-Za-z-]+)$")
_TOKEN = re.compile(r"^\((?P<word>[A-Za-z]+)\)\s+(?P<name>.+)$")
_SHARED = ("Instruction Cards", "Flyer Images")
_POPPER_MORE = ("GameSelect", "Other1", "Other2")


def norm(name: str) -> str:
    """The form two names are compared in: one Unicode form, no case, no edge spaces."""
    return unicodedata.normalize("NFC", name).lower().strip()


def names_of(name: str) -> set[str]:
    """The names a file might carry for a game called `name`: as written, and with the
    characters a Windows file name cannot hold dropped."""
    written = norm(name)
    dropped = " ".join(written.translate(_NOT_IN_A_FILE_NAME).split())
    return {form for form in (written, dropped) if form}


def kind_of(kind_or_word: str, extension: str) -> str | None:
    """The kind of ours a file of this extension is, given the word or kind its folder or
    name gives it; None where the extension is none the kind can use."""
    pair = PAIRS.get(kind_or_word.lower()) or _BY_KIND.get(kind_or_word)
    if pair is None:
        return None
    extension = extension.lower()
    if extension in IMAGE:
        return pair[0] if not pair[0].startswith("audio") else None
    if extension in VIDEO:
        return pair[1]
    if extension in AUDIO:
        return pair[0] if pair[0].startswith("audio") else None
    return None


@dataclass(frozen=True)
class Item:
    kind: str
    key: str
    path: str
    name: str
    size: int


@dataclass
class Scan:
    prefix: str = ""
    by_name: dict[str, list[Item]] = field(default_factory=dict)
    by_vps: dict[str, list[Item]] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)

    def games(self) -> int:
        return len(self.by_name)


def _housekeeping(name: str) -> bool:
    folded = name.strip().lower()
    return folded.startswith(".") or folded in _HOUSEKEEPING


def _scan(folder: Path) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(folder) as entries:
            return [entry for entry in entries if not _housekeeping(entry.name)]
    except OSError:
        return []


def _dirs(folder: Path) -> dict[str, str]:
    """The folders directly in `folder`, by lowercase name."""
    return {entry.name.lower(): entry.name for entry in _scan(folder) if _is_dir(entry)}


def _is_dir(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_dir()
    except OSError:
        return False


def _is_file(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_file()
    except OSError:
        return False


def _files(folder: Path) -> list[os.DirEntry[str]]:
    return [entry for entry in _scan(folder) if _is_file(entry)]


def _size(entry: os.DirEntry[str]) -> int:
    try:
        return entry.stat().st_size
    except OSError:
        return 0


def _key(root: Path, entry: os.DirEntry[str]) -> str:
    try:
        relative = Path(entry.path).relative_to(root).as_posix()
    except ValueError:
        relative = entry.path
    return hashlib.sha1(relative.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _inside(root: Path, path: str) -> bool:
    try:
        Path(os.path.realpath(path)).relative_to(os.path.realpath(root))
    except (OSError, ValueError):
        return False
    return True


def _add(scan: Scan, root: Path, entry: os.DirEntry[str], name: str, kind: str,
         vps: str = "") -> None:
    if entry.is_symlink() and not _inside(root, entry.path):
        return
    key = f"{scan.prefix}.{_key(root, entry)}"
    item = Item(kind=kind, key=key, path=entry.path, name=entry.name, size=_size(entry))
    scan.paths[key] = entry.path
    scan.by_name.setdefault(norm(name), []).append(item)
    if vps:
        scan.by_vps.setdefault(vps, []).append(item)


def _kind_dirs(kinds: dict[str, str], folder: Path) -> list[tuple[str, Path]]:
    """(kind, folder) for each of a layout's folders found under `folder`, in any case."""
    found: list[tuple[str, Path]] = []
    for name, kind in kinds.items():
        here = folder
        for part in PurePosixPath(name).parts:
            actual = _dirs(here).get(part.lower())
            if actual is None:
                break
            here = here / actual
        else:
            found.append((kind, here))
    return found


def _read_kind_folders(scan: Scan, root: Path, folders: Iterable[tuple[str, Path]]) -> None:
    for kind, folder in folders:
        for entry in _files(folder):
            stem, extension = os.path.splitext(entry.name)
            if _BACKUP.search(stem):
                continue
            wanted = kind_of(kind, extension)
            if wanted:
                _add(scan, root, entry, stem, wanted)


def _popper_roots(folder: Path, holds_popper: Callable[[Path], bool]) -> list[Path]:
    if holds_popper(folder):
        return [folder]
    return [Path(entry.path) for entry in _scan(folder)
            if _is_dir(entry) and holds_popper(Path(entry.path))]


def detect(folder: Path, holds_popper: Callable[[Path], bool],
           pinballx_kinds: dict[str, str]) -> str:
    """Which layout `folder` is: one of `POPPER`, `PINBALLX`, `TABLES` or `PLAIN`, or ""
    where it holds nothing this can read."""
    if holds_popper(folder) or any(holds_popper(Path(e.path)) for e in _scan(folder)
                                   if _is_dir(e)):
        return POPPER
    if any(_pinballx_holds(base, pinballx_kinds) for base in _pinballx_bases(folder)):
        return PINBALLX
    if _tables_held(folder):
        return TABLES
    if any(_plain(entry.name) for entry in _files(folder)):
        return PLAIN
    return ""


def _pinballx_bases(folder: Path) -> list[Path]:
    """`folder`, and the `Media` folder inside it where the person gave the install folder."""
    media = _dirs(folder).get("media")
    return [folder, folder / media] if media else [folder]


def _pinballx_holds(base: Path, kinds: dict[str, str]) -> bool:
    return bool(_pinballx_folders(base, kinds)) or any(
        _pinballx_folders(Path(e.path), kinds) for e in _scan(base) if _is_dir(e))


def _pinballx_folders(folder: Path, kinds: dict[str, str]) -> list[tuple[str, Path]]:
    """The layout's own folders under `folder`, leaving out the two every system shares."""
    own = {name: kind for name, kind in kinds.items()
           if name.split("/")[0] not in _SHARED}
    return _kind_dirs(own, folder)


def _tables_held(folder: Path) -> list[Path]:
    held = []
    for entry in _scan(folder):
        if not _is_dir(entry):
            continue
        inside = Path(entry.path)
        names = {one.name.lower() for one in _scan(inside)}
        if "medias" in names or any(name.endswith((".info", ".vpx")) for name in names):
            held.append(inside)
    return held


def _plain(filename: str) -> tuple[str, str] | None:
    stem, extension = os.path.splitext(filename)
    found = _WORD.match(stem)
    if found and kind_of(found["word"], extension):
        return found["name"], kind_of(found["word"], extension) or ""
    return None


def _vps_of(folder: Path) -> str:
    for entry in _files(folder):
        if not entry.name.lower().endswith(".info"):
            continue
        try:
            with open(entry.path, encoding="utf-8") as handle:
                info = json.load(handle).get("Info") or {}
        except (OSError, ValueError, AttributeError):
            continue
        found = info.get("VPSId") if isinstance(info, dict) else ""
        if isinstance(found, str) and found.strip():
            return found.strip()
    return ""


def read(folder: Path, layout: str, prefix: str,
         popper_dirs: Callable[[Path], list[tuple[str, str]]],
         holds_popper: Callable[[Path], bool], pinballx_kinds: dict[str, str],
         popper_kinds: dict[str, str]) -> Scan:
    """Everything in `folder` that is one of our kinds, as the layout says whose it is."""
    scan = Scan(prefix=prefix)
    if layout == POPPER:
        for root in _popper_roots(folder, holds_popper):
            _read_kind_folders(scan, folder, [
                (popper_kinds.get(asked, asked), root / on_disk)
                for asked, on_disk in popper_dirs(root) if asked in popper_kinds])
    elif layout == PINBALLX:
        shared = {name: kind for name, kind in pinballx_kinds.items()
                  if name.split("/")[0] in _SHARED}
        for base in _pinballx_bases(folder):
            roots = [base] if _pinballx_folders(base, pinballx_kinds) else [
                Path(e.path) for e in _scan(base)
                if _is_dir(e) and _pinballx_folders(Path(e.path), pinballx_kinds)]
            for root in roots:
                _read_kind_folders(scan, folder, _pinballx_folders(root, pinballx_kinds))
            _read_kind_folders(scan, folder, _kind_dirs(shared, base))
    elif layout == TABLES:
        for table in _tables_held(folder):
            vps = _vps_of(table)
            for place in (table, table / "medias"):
                for entry in _files(place):
                    _add_table(scan, folder, table, entry, vps)
    elif layout == PLAIN:
        for entry in _files(folder):
            found = _plain(entry.name)
            if found:
                _add(scan, folder, entry, found[0], found[1])
    return scan


def _add_table(scan: Scan, root: Path, table: Path, entry: os.DirEntry[str], vps: str) -> None:
    stem, extension = os.path.splitext(entry.name)
    token = _TOKEN.match(stem)
    word = token["word"] if token else stem
    kind = kind_of(word, extension)
    if kind and (token or Path(entry.path).parent.name.lower() == "medias"):
        _add(scan, root, entry, table.name, kind, vps)
