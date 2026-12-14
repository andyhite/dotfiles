"""Merge packages.yml across layers into one spec per package name.

A layer file is a mapping name -> value:
  "mise"    shorthand for {via: mise}
  {...}     overlay merged onto the earlier spec (changing `via` clears installer fields)
  false     remove the package
  null      declared, source required from a later layer

Errors from the private layer (<home>/.config/dot) never echo names, fields or values.
"""
from pathlib import Path

import yaml

VIAS = {"mise", "brew", "cask", "apt", "uv", "installer", "gh", "omp", "skill"}
FIELDS = {"via", "id", "version", "url", "shell", "update", "marketplace", "postInstall"}
# Fields that only mean something for one installer; dropped when `via` changes.
PER_VIA = FIELDS - {"via"}
NEEDS_ID = {"gh", "omp", "skill"}
SHELLS = {"sh", "bash"}


class _Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        seen = set()
        for k, _ in node.value:
            key = self.construct_object(k, deep=True)
            if key in seen:
                raise yaml.YAMLError("duplicate key")
            seen.add(key)
        return super().construct_mapping(node, deep)


def _private(layer: Path) -> bool:
    return Path(layer).parts[-2:] == (".config", "dot")


def _label(layer: Path) -> str:
    return f"{Path(layer).name}/packages.yml"


def _nonempty(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def read_packages(layer: Path) -> dict:
    """Raw packages.yml of one layer ({} if absent). Errors never echo file content."""
    label = _label(layer)
    try:
        text = (Path(layer) / "packages.yml").read_text()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError):
        raise ValueError(f"{label}: cannot read") from None
    try:
        data = yaml.load(text, _Loader)
    except yaml.YAMLError as e:
        why = "duplicate package name" if "duplicate key" in str(e) else "invalid YAML"
        raise ValueError(f"{label}: {why}") from None
    except Exception:  # e.g. unhashable keys, bad timestamps
        raise ValueError(f"{label}: invalid YAML") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{label}: expected a mapping of package names")
    if not all(_nonempty(k) and k == k.strip() for k in data):
        raise ValueError(f"{label}: package names must be non-empty strings")
    return data


def _overlay(name: str, old: dict | None, new) -> dict:
    if isinstance(new, str):
        new = {"via": new}
    if not isinstance(new, dict):
        raise ValueError(f"package {name!r}: expected string, mapping, false or null")
    bad = [str(k) for k in new if k not in FIELDS]
    if bad:
        raise ValueError(f"package {name!r}: unknown field {bad[0]!r}")
    if "via" in new and not (isinstance(new["via"], str) and new["via"] in VIAS):
        raise ValueError(f"package {name!r}: unknown via {new['via']!r}")
    spec = dict(old or {})
    if "via" in new and spec.get("via") not in (None, new["via"]):
        spec = {k: v for k, v in spec.items() if k not in PER_VIA}
    spec.update(new)
    return spec


def _check_post(name: str, post) -> None:
    ok = isinstance(post, list)
    for item in post if ok else ():
        argv = item.get("zshCompletion") if isinstance(item, dict) and list(item) == ["zshCompletion"] else None
        ok = ok and isinstance(argv, list) and argv and all(_nonempty(a) for a in argv)
    if not ok:
        raise ValueError(f"package {name!r}: postInstall must be a list of {{zshCompletion: [argv...]}}")


def _check(name: str, spec: dict) -> None:
    via = spec.get("via")
    if via is None:
        raise ValueError(f"package {name!r}: no source resolved (set via)")
    if via in NEEDS_ID:
        if not name.startswith(via + '/') or 'postInstall' in spec:
            raise ValueError(f'expected a {via}/name entry without shell completions')
        name = name.split('/', 1)[1]
    # Completion filenames and skill directories must stay within their destination.
    if not name or '/' in name or name.startswith(('-', '.')) or any(c.isspace() for c in name):
        raise ValueError('invalid package name')
    for f in ("id", "version", "url", "shell", "marketplace"):
        if f in spec and not _nonempty(spec[f]):
            raise ValueError(f"package {name!r}: {f} must be a non-empty string")
    if spec.get('id', '').startswith('-'):
        raise ValueError('package id cannot be a command-line option')
    if via == "installer":
        if "url" not in spec or "shell" not in spec:
            raise ValueError(f"package {name!r}: installer needs url and shell")
        if not spec["url"].startswith("https://"):
            raise ValueError(f"package {name!r}: installer url must be https")
        if spec["shell"] not in SHELLS:
            raise ValueError(f"package {name!r}: installer shell must be sh or bash")
        if "update" in spec:
            argv = spec["update"]
            if not isinstance(argv, list) or not argv or not all(_nonempty(arg) for arg in argv):
                raise ValueError(f"package {name!r}: update must be a nonempty command array")
    elif any(key in spec for key in ("url", "shell", "update")):
        raise ValueError(f"package {name!r}: url/shell/update only apply to installer")
    if via in NEEDS_ID and "id" not in spec:
        raise ValueError(f"package {name!r}: {via} needs an id")
    if "marketplace" in spec and via != "omp":
        raise ValueError(f"package {name!r}: marketplace only applies to omp")
    if "version" in spec and via != "mise":
        raise ValueError(f"package {name!r}: version only applies to mise")
    if "postInstall" in spec:
        _check_post(name, spec["postInstall"])


def resolve(layers: list[Path]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    secret: set[str] = set()  # names the private layer touched: errors stay generic
    for layer in layers:
        label, private = _label(layer), _private(layer)
        for name, val in read_packages(layer).items():
            if private:
                secret.add(name)
            if val is False:
                out.pop(name, None)
            elif val is None:
                out.setdefault(name, {})
            else:
                try:
                    out[name] = _overlay(name, out.get(name), val)
                except ValueError as e:
                    raise ValueError(f"{label}: invalid package entry" if private else f"{label}: {e}") from None
    for name, spec in out.items():
        try:
            _check(name, spec)
        except ValueError as e:
            raise ValueError("private packages.yml: invalid package entry" if name in secret else str(e)) from None
    return out
