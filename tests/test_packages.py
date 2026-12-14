import tempfile
import unittest
from pathlib import Path

from lib.packages import read_packages, resolve


class PackagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def layers(self, *texts):
        tmp = Path(tempfile.mkdtemp(dir=self.base))
        out = []
        for i, text in enumerate(texts):
            layer = tmp / f"l{i}"
            layer.mkdir()
            if text is not None:
                (layer / "packages.yml").write_text(text)
            out.append(layer)
        return out

    def test_shorthand_and_missing_layer(self):
        self.assertEqual(resolve(self.layers("fd: mise", None)), {"fd": {"via": "mise"}})

    def test_null_resolved_by_child(self):
        self.assertEqual(resolve(self.layers("git: null", "git: brew")), {"git": {"via": "brew"}})

    def test_unresolved_null(self):
        with self.assertRaisesRegex(ValueError, "no source"):
            resolve(self.layers("git: null"))

    def test_false_removes_and_readd(self):
        self.assertEqual(resolve(self.layers("a: mise", "a: false")), {})
        self.assertEqual(resolve(self.layers("a: mise", "a: false", "a: brew")), {"a": {"via": "brew"}})

    def test_via_change_clears_version_and_installer_fields(self):
        r = resolve(self.layers("n: {via: mise, version: '1', id: x}", "n: {version: '2'}", "n: brew"))
        self.assertEqual(r["n"], {"via": "brew"})

    def test_overlay_same_via_keeps_fields(self):
        r = resolve(self.layers("n: {via: mise, id: x}", "n: {version: '1'}"))
        self.assertEqual(r["n"], {"via": "mise", "id": "x", "version": "1"})

    def test_duplicate_key_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_packages(self.layers("a: mise\na: brew")[0])

    def test_invalid_specs(self):
        post = "postInstall: [{zshCompletion: [a]}]"
        for bad in ("a: nope", "a: {via: mise, bogus: 1}", "a: [x]", "a: {via: installer}",
                    "a: true", "a: {via: mise, id: 3}", "a: {via: [x]}", "a: {via: mise, id: ''}",
                    "a: {via: installer, url: 'http://x', shell: sh}",
                    "a: {via: installer, url: 'https://x', shell: zsh}",
                    "a: {via: installer, url: 'https://x', shell: sh, update: []}",
                    "a: {via: installer, url: 'https://x', shell: sh, update: 'a update'}",
                    "a: {via: installer, url: 'https://x', shell: sh, update: [a, 1]}",
                    "a: {via: mise, update: [a, update]}",
                    "a: {via: gh}", "a: {via: brew, version: '1'}", "a: {via: brew, marketplace: m}",
                    "a: {via: mise, postInstall: x}", "a: {via: mise, postInstall: [x]}",
                    "a: {via: mise, postInstall: [{zshCompletion: []}]}",
                    "a: {via: mise, postInstall: [{zshCompletion: [1]}]}",
                    "a: {via: mise, postInstall: [{other: [a]}]}",
                    "'': mise", "1: mise", "? [x]\n: mise"):
            with self.assertRaises(ValueError, msg=bad):
                resolve(self.layers(bad))
        resolve(self.layers(f"a: {{via: mise, {post}}}"))

    def test_private_layer_errors_are_generic(self):
        tmp = self.base / ".config" / "dot"
        tmp.mkdir(parents=True)
        for bad in ("zzname: {via: mise, zzfield: zzval}", "zzname: zzvia", "zzname: {via: brew, version: zzv}",
                    "zzname: null"):
            (tmp / "packages.yml").write_text(bad)
            with self.assertRaises(ValueError) as c:
                resolve([tmp])
            self.assertNotIn("zz", str(c.exception), bad)

    def test_yaml_error_sanitized(self):
        with self.assertRaises(ValueError) as c:
            read_packages(self.layers("secret: [unclosed")[0])
        self.assertNotIn("secret", str(c.exception))
        self.assertNotIn("unclosed", str(c.exception))

    def test_repo_manifest_resolves_per_os(self):
        root = Path(__file__).resolve().parent.parent / "common"
        mac = resolve([root, root / "_macos"])
        linux = resolve([root, root / "_linux"])
        self.assertEqual(linux["omp"]["via"], "installer")
        self.assertEqual(mac["mise"]["via"], "brew")
        self.assertIn("bash", mac)
        self.assertNotIn("bash", linux)


if __name__ == "__main__":
    unittest.main()
