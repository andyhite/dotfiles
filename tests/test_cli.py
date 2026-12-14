import io
import json
import plistlib
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

from lib import files, packages
from lib.bootstrap import seed_local
from lib.cli import ROOT, arguments, main, run
from lib.layers import detect, target_layers


class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / 'Andy & Co'
        self.home.mkdir()

    def test_sync_scopes_isolate_conflicts(self):
        local = self.home / '.config/dot/packages.yml'
        local.parent.mkdir(parents=True)
        local.write_text('unresolved: null\n')
        with redirect_stdout(io.StringIO()), patch('lib.provision._real_run', side_effect=AssertionError):
            self.assertEqual(run(arguments(['sync', '--files']), ROOT, self.home), 0)
            self.assertTrue((self.home / '.zshrc').is_symlink())
            local.write_text('{}')
            config = self.home / '.omp/agent/config.yml'
            config.write_text('local changes')
            with patch('lib.cli.provision.install', return_value=[]) as install, \
                    patch('lib.cli.provision.finish', return_value=[]) as finish:
                self.assertEqual(run(arguments(['sync', '--tools']), ROOT, self.home), 0)
                self.assertEqual(config.read_text(), 'local changes')
                install.assert_called_once()
                finish.assert_not_called()
                self.assertEqual(run(arguments(['sync', '--backup']), ROOT, self.home), 0)
                finish.assert_called_once()
            saved, = (self.home / '.local/state/dot/backups').glob('*/.omp/agent/config.yml')
            self.assertEqual(saved.read_text(), 'local changes')

    def test_pull_restarts_once_with_original_scope(self):
        with patch('sys.argv', ['dot', 'sync', '--files', '--pull', '--backup', '--host', 'travel']), \
                patch('lib.bootstrap.subprocess.run') as git, \
                patch('lib.bootstrap.os.execv', side_effect=SystemExit) as restart:
            with self.assertRaises(SystemExit):
                main()
            git.assert_called_once_with(['git', 'pull', '--ff-only'], cwd=ROOT, check=True)
            restart.assert_called_once_with(ROOT / 'dot', ['dot', 'sync', '--files', '--backup', '--host', 'travel'])

    def test_pull_preview_does_not_pull_or_deploy(self):
        with patch('sys.argv', ['dot', 'sync', '--pull', '--dry-run']), \
                patch('lib.cli.Path.home', return_value=self.home), \
                patch('lib.cli.detect', return_value='linux/vm'), \
                patch('lib.bootstrap.subprocess.run') as git:
            self.assertEqual(main(), 0)
            git.assert_not_called()
            self.assertEqual(list(self.home.iterdir()), [])

    def test_sync_rejects_ambiguous_scope(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            arguments(['sync', '--files', '--tools'])
        self.assertEqual(error.exception.code, 2)

    def test_each_device_and_tracked_host_applies_twice(self):
        targets = ['macos/desktop', 'macos/laptop', 'linux/vm']
        for system in ('macos', 'linux'):
            for host in (ROOT / 'common' / f'_{system}').glob('_*/_*'):
                if host.is_dir():
                    targets.append(f'{system}/{host.parent.name[1:]}/{host.name[1:]}')
        for target in targets:
            with self.subTest(target=target), redirect_stdout(io.StringIO()):
                home = self.home / target
                home.mkdir(parents=True)
                layers = target_layers(ROOT, target)
                packages.resolve(layers)
                entries = files.plan(ROOT, home, layers)
                self.assertTrue(files.reconcile(home, entries, apply=True, dry_run=True))
                self.assertEqual(list(home.iterdir()), [])
                self.assertTrue(files.reconcile(home, entries, apply=True))
                self.assertTrue((home / '.zshrc').is_symlink())
                self.assertTrue((home / '.local/bin/dot').samefile(ROOT / 'dot'))
                self.assertTrue((home / '.config/nvim').samefile(entries['.config/nvim'].source))
                self.assertEqual((home / '.omp/agent/config.yml').stat().st_mode & 0o777, 0o600)
                private = home / '.zshrc.local'
                self.assertFalse(private.is_symlink())
                self.assertEqual(private.stat().st_mode & 0o777, 0o600)
                private.write_text('private change')
                self.assertTrue(files.reconcile(home, entries, apply=True))
                self.assertTrue(files.reconcile(home, entries))
                self.assertEqual(private.read_text(), 'private change')
                mac = target.startswith('macos/')
                self.assertEqual((home / '.ssh').stat().st_mode & 0o777, 0o700)
                self.assertEqual((home / '.ssh/config.local').stat().st_mode & 0o777, 0o600)
                self.assertTrue((home / '.local/bin/runpod-ssh-proxy').stat().st_mode & 0o100)
                mcp = home / '.omp/agent/mcp.json'
                self.assertEqual(mcp.exists(), mac)
                fb = home / '.config/filebrowser-quantum/config.yaml'
                settings = yaml.safe_load(fb.read_text())
                self.assertEqual(settings['http'], {'listen': '127.0.0.1', 'port': 8380})
                self.assertEqual([s['path'] for s in settings['server']['sources']], ['Public'])
                self.assertTrue(settings['auth']['methods']['password']['enabled'])
                self.assertEqual((home / '.config/systemd/user/filebrowser-quantum.service').exists(), not mac)
                self.assertEqual((home / 'Library').exists(), mac)
                self.assertEqual((home / '.dstack/server/config.yml').exists(), mac)
                if mac:
                    self.assertEqual(set(json.loads(mcp.read_text())['mcpServers']), {'things', 'runpod'})
                    fb_agent = home / 'Library/LaunchAgents/com.andyhite.filebrowser-quantum.plist'
                    agent = plistlib.loads(fb_agent.read_bytes())
                    executable = home / '.local/share/mise/installs/github-gtsteffaniak-filebrowser/latest/filebrowser-quantum'
                    self.assertEqual(agent['ProgramArguments'][0], str(executable))
                    self.assertEqual(agent['ProgramArguments'][-1], str(fb))
                    self.assertEqual(agent['WorkingDirectory'], str(home))
                    plist = home / 'Library/LaunchAgents/com.andyhite.things-mcp.plist'
                    config = plistlib.loads(plist.read_bytes())
                    self.assertIn(str(home / '.local/bin/things-mcp'), config['ProgramArguments'])

    @patch('lib.layers.platform.system', return_value='Darwin')
    def test_apple_hardware_and_saved_overrides(self, _):
        readings = [b"AC Power\n -InternalBattery-0 100%", 'travel\n', b"AC Power\n -UPS", 'desk\n']
        with patch('lib.layers.subprocess.check_output', side_effect=readings):
            self.assertEqual(detect(self.home), 'macos/laptop/travel')
            self.assertEqual(detect(self.home), 'macos/desktop/desk')
        seed_local(self.home, 'desktop', 'my-mac', False)
        self.assertEqual(detect(self.home), 'macos/desktop/my-mac')
        with self.assertRaises(ValueError):
            target_layers(ROOT, 'macos/desktop/..')

    def test_preserve_conditional_git_identity_once(self):
        config = self.home / '.gitconfig'
        config.write_text('[includeIf "gitdir:~/Work Projects/"]\n\tpath = ~/.gitconfig-work\n'
                          '[includeIf "gitdir:~/other/"]\n\tpath = ~/.other\n')
        (self.home / '.gitconfig-work').touch()
        seed_local(self.home, None, None, False)
        work = self.home / '.config/dot/work.gitconfig'
        self.assertEqual(work.read_text(), '[includeIf "gitdir:~/Work Projects/"]\n\tpath = ~/.gitconfig-work\n')
        self.assertEqual(work.stat().st_mode & 0o777, 0o600)
        work.write_text('edited')
        seed_local(self.home, None, None, False)
        self.assertEqual(work.read_text(), 'edited')

    @patch('lib.layers.platform.system', return_value='Linux')
    @patch('lib.layers.platform.node', return_value='ephemeral')
    def test_local_package_overlay_is_private_and_not_used_for_other_targets(self, *_):
        local = self.home / '.config/dot/packages.yml'
        local.parent.mkdir(parents=True)
        local.write_text('git: false\nprivate-tool: mise\n')
        self.assertEqual(detect(self.home), 'linux/vm/ephemeral')
        for options in ([], ['--target', 'linux/vm']):
            output = io.StringIO()
            with redirect_stdout(output):
                run(arguments(['packages', *options]), ROOT, self.home)
            self.assertNotIn('private-tool', output.getvalue())
            self.assertEqual('\ngit apt ' in output.getvalue(), bool(options))
        with self.assertRaises(ValueError):
            run(arguments(['capture', '.omp/agent/models.yml']), ROOT, self.home)

    def test_device_host_and_local_precedence(self):
        root = self.home / 'checkout'
        common = root / 'common'
        mac = common / '_macos'
        layers = [common, mac, mac / '_laptop', mac / '_laptop/_travel']
        for index, layer in enumerate(layers):
            (layer / 'symlinks').mkdir(parents=True)
            (layer / 'symlinks/.example').write_text(str(index))
            (layer / 'packages.yml').write_text(f'tool: {{via: mise, version: \"{index}\"}}')
        local = self.home / '.config/dot'
        local.mkdir(parents=True)
        (local / 'packages.yml').write_text('tool: {version: \"private\"}')
        self.assertEqual(packages.resolve(layers)['tool']['version'], '3')
        self.assertEqual(packages.resolve(layers + [local])['tool']['version'], 'private')
        self.assertEqual(files.plan(root, self.home, layers)['.example'].source.read_text(), '3')
        output = io.StringIO()
        with redirect_stdout(output):
            run(arguments(['diff', '--between', 'macos/desktop', 'macos/laptop/travel']), root, self.home)
        self.assertRegex(output.getvalue(), r'~ package\s+tool')
        self.assertRegex(output.getvalue(), r'~ file\s+\.example')
