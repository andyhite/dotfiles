"""Map layered repo files onto $HOME and reconcile them."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from xml.sax.saxutils import escape

from lib import output

KINDS = (("symlinks", "link"), ("copies", "copy"), ("seeds", "seed"))
HOME_TOKEN = b"{{ home }}"
STATE = Path(".local/state/dot")
TAILSCALE_KEY = ".local/bin/tailscale"
TAILSCALE_APP = Path("/Applications/Tailscale.app")  # ponytail: fixed path, add lookup if installed elsewhere
PRIVATE_KEYS = {".omp/agent/config.yml", ".omp/agent/mcp.json"}  # always 0600, never linked
PRIVATE_TOPS = {".omp", ".ssh", "Library"}  # new top-level dirs created 0700
ALIASES = {
    "tern": "Library/Application Support/Tern/settings.json",
    "omp": ".omp/agent/config.yml",
}


@dataclass(frozen=True)
class Entry:
    source: Path
    kind: str  # link | copy | seed
    private: bool = False  # 0600 file, 0700 new parents


def _walk(base: Path):
    for dirpath, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if not (Path(dirpath, d).is_symlink())]
        # Link the whole active layer's tree so plugin writes stay in the checkout.
        if base.name == "symlinks" and Path(dirpath) == base / ".config" and "nvim" in dirs:
            dirs.remove("nvim")
            yield Path(dirpath, "nvim")
        for n in names:
            if n != ".DS_Store":
                yield Path(dirpath, n)


def _key(rel: Path) -> str:
    parts = rel.parts
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"invalid target path: {rel}")
    return PurePosixPath(*parts).as_posix()


def plan(root: Path, home: Path, layers: list[Path]) -> dict[str, Entry]:
    private = home / ".config/dot"
    out: dict[str, Entry] = {
        ".local/bin/dot": Entry(root / "dot", "link"),
    }
    seed_keys: set[str] = set()
    for layer in layers:
        if layer == private:
            continue
        seen: dict[str, str] = {}
        for sub, kind in KINDS:
            base = layer / sub
            if not base.is_dir() or base.is_symlink():
                continue
            for src in _walk(base):
                if src.is_symlink():
                    raise ValueError(f"symlink not allowed in layer: {src.relative_to(layer)}")
                key = _key(src.relative_to(base))
                if key.startswith(".config/dot/") and not (kind == "seed" and key == ".config/dot/packages.yml"):
                    raise ValueError("the local dot profile is private")
                if key in seen:
                    raise ValueError(f"{key} defined by both {seen[key]} and {sub} in {layer.name}")
                seen[key] = sub
                if key in seed_keys and kind != "seed":
                    raise ValueError(f"{key} is a seed; it cannot become {kind}")
                if kind == "seed":
                    seed_keys.add(key)
                if key in PRIVATE_KEYS and kind == "link":
                    raise ValueError(f"{key} is private; it cannot be linked")
                out[key] = Entry(src, kind, kind == "seed" or key in PRIVATE_KEYS)
    if not TAILSCALE_APP.exists():
        out.pop(TAILSCALE_KEY, None)
    for key in out:
        parent = PurePosixPath(key).parent
        while str(parent) != ".":
            if parent.as_posix() in out:
                raise ValueError(f"{key} collides with file {parent}")
            parent = parent.parent
    return dict(sorted(out.items()))


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _bad_parent(home: Path, key: str) -> bool:
    p = home
    for part in PurePosixPath(key).parts[:-1]:
        p = p / part
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            return True
    return False


def _mkparents(path: Path, home: Path, private: bool) -> None:
    missing = []
    p = path.parent
    while p != home and not p.exists():
        missing.append(p)
        p = p.parent
    for d in reversed(missing):
        mode = 0o700 if private or d.relative_to(home).parts[0] in PRIVATE_TOPS else 0o755
        d.mkdir(mode=mode)
        d.chmod(mode)


def _write(path: Path, data: bytes, mode: int) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".dot-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _state_ok(home: Path) -> bool:
    p = home
    for part in STATE.parts:
        p = p / part
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            return False
    return True


def _load(home: Path) -> dict[str, str]:
    try:
        d = json.loads((home / STATE / "hashes.json").read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(home: Path, hashes: dict[str, str]) -> None:
    d = home / STATE
    _mkparents(d / "x", home, True)
    d.mkdir(mode=0o700, exist_ok=True)
    _write(d / "hashes.json", json.dumps(hashes, sort_keys=True).encode(), 0o600)


def _backup_dest(home: Path, stamp: str, key: str) -> Path:
    n = 0
    while True:
        dest = home / STATE / "backups" / (stamp if n == 0 else f"{stamp}-{n}") / key
        if _bad_parent(home, str(dest.relative_to(home))):
            raise ValueError("unsafe backup directory")
        if not os.path.lexists(dest):
            return dest
        n += 1


def reconcile(home: Path, entries: dict[str, Entry], *, apply: bool = False,
              dry_run: bool = False, backup: bool = False) -> bool:
    write = apply and not dry_run
    if not _state_ok(home):
        raise ValueError("unsafe state directory (symlink or file in the way)")
    hashes = _load(home)
    new_hashes = dict(hashes)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    changes = conflicts = 0

    def say(tag: str, key: str) -> None:
        if tag.startswith("conflict"):
            kind = "fail"
        elif tag == "backup+replace":
            kind, tag = "warn", "back up + replace"
        elif tag in ("update", "chmod"):
            kind = "change"
        else:
            kind = "add"
        output.row(kind, tag, f"~/{key}")

    for key, e in entries.items():
        t = home / key
        if _bad_parent(home, key):
            say("conflict (unsafe parent)", key)
            conflicts += 1
            continue
        exists = t.is_symlink() or t.exists()
        if e.kind == "seed":
            if exists:
                continue
            say("seed", key)
            changes += 1
            if write:
                _mkparents(t, home, True)
                try:
                    fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                except FileExistsError:
                    continue
                with os.fdopen(fd, "wb") as f:
                    f.write(e.source.read_bytes())
            continue

        if e.kind == "link":
            wsha = _sha(str(e.source).encode())
            ok = t.is_symlink() and Path(os.readlink(t)) == e.source
            # a link we made earlier (hash of its old target) may be repointed
            managed = t.is_symlink() and hashes.get(key) == _sha(os.readlink(t).encode())
            drift = False
            if ok and apply and hashes.get(key) != wsha:
                new_hashes[key] = wsha
        else:
            want = e.source.read_bytes()
            private = e.private
            if HOME_TOKEN in want:
                # Render before hashing so drift checks compare deployed bytes.
                path = escape(str(home)) if key.endswith(".plist") else str(home)
                want = want.replace(HOME_TOKEN, path.encode())
                private = True
            wsha = _sha(want)
            ok = False
            drift = False
            if t.is_file() and not t.is_symlink():
                cur = _sha(t.read_bytes())
                ok = cur == wsha
                drift = not ok and cur != hashes.get(key)
                if ok and apply and hashes.get(key) != wsha:
                    new_hashes[key] = wsha
                if ok and private and t.stat().st_mode & 0o077:
                    say("chmod", key)
                    changes += 1
                    if write:
                        t.chmod(0o600)
            elif exists:
                drift = True
            action = "update" if exists else "create"
        if ok:
            continue
        if e.kind == "link":
            action = "symlink"
            drift = exists and not managed  # unmanaged occupant is a conflict
        if drift:
            if not backup:
                say("conflict", key)
                conflicts += 1
                continue
            say("backup+replace", key)
            changes += 1
            if write:
                dest = _backup_dest(home, stamp, key)
                _mkparents(dest, home, True)
                shutil.move(str(t), str(dest))
        else:
            say(action, key)
            changes += 1
        if write:
            if e.kind == "link":
                _mkparents(t, home, False)
                if t.is_symlink():
                    t.unlink()  # only reached for our own earlier link
                t.symlink_to(e.source)
                new_hashes[key] = wsha
            else:
                _mkparents(t, home, private)
                mode = 0o600 if private else (0o755 if os.access(e.source, os.X_OK) else 0o644)
                _write(t, want, mode)
                new_hashes[key] = wsha
    if write and new_hashes != hashes:
        _save(home, new_hashes)
    summary = "  /  ".join(f"{n} {word}{'s' if n != 1 else ''}" for n, word in
                          [(len(entries), "file"), (changes, "change"), (conflicts, "conflict")])
    output.row("fail" if conflicts else "info" if changes else "ok", summary)
    return conflicts == 0 and (apply or changes == 0)


def capture(home: Path, entries: dict[str, Entry], name: str, dry_run: bool = False) -> str:
    if not _state_ok(home):
        raise ValueError("unsafe state directory (symlink or file in the way)")
    key = ALIASES.get(name, name)
    e = entries.get(key)
    if e is None or e.kind != "copy":
        raise ValueError(f"not a captureable copy: {name}")
    t = home / key
    if _bad_parent(home, key) or t.is_symlink() or not t.is_file():
        raise ValueError(f"cannot capture {key}: not a regular file in a safe path")
    if e.source.is_symlink() or not e.source.is_file():
        raise ValueError(f"cannot capture {key}: repo source is not a regular file")
    src = e.source.read_bytes()
    if HOME_TOKEN in src:
        raise ValueError(f"cannot capture {key}: edit the source to preserve the home placeholder")
    data = t.read_bytes()
    if data == src:
        output.row("ok", "unchanged", f"~/{key}")
        return key
    if _load(home).get(key) != _sha(src):
        raise ValueError(f"cannot capture {key}: repo source changed since last apply; reconcile first")
    output.row("change", "capture", f"~/{key}")
    if not dry_run:
        _write(e.source, data, e.source.stat().st_mode & 0o777)
        hashes = _load(home)
        hashes[key] = _sha(data)
        _save(home, hashes)
    return key
