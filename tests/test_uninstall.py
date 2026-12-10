"""Uninstall only the selected registered package in an isolated environment."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from plugg import core, licensing, uninstall, vendors
from test_core import fake_pe

CODE = '{CCD20C13-43D6-47A4-9164-21D010D6E885}'


class UninstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = core.Store(self.root / 'library', self.root / 'published')
        self.job = self.store.ingest(fake_pe(self.root / 'setup.exe'))
        self.directory = self.store.prefix(self.job).parent
        (self.directory / 'prefix/drive_c').mkdir(parents=True)
        (self.directory / 'launch-full-proton').write_text('fixture')
        with self.store.db() as db:
            db.execute("UPDATE jobs SET status='ready' WHERE id=?", (self.job,))
        self.write_registry()

    def write_registry(self, entries=None, hive='system.reg'):
        if entries is None:
            entries = [(CODE, {'DisplayName': 'Archetype Plini X', 'Publisher': 'Neural DSP',
                              'UninstallString': 'MsiExec.exe /I' + CODE, 'WindowsInstaller': 1})]
        lines = ['WINE REGISTRY Version 2']
        for key, values in entries:
            section = 'Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\' + key
            lines.append('[' + section.replace('\\', '\\\\') + ']')
            for name, value in values.items():
                value = ('dword:%08x' % value if isinstance(value, int) else
                         ('str(2):' if name == 'UninstallString' else '') + json.dumps(value))
                lines.append(json.dumps(name) + '=' + value)
        (self.directory / 'prefix' / hive).write_text('\n'.join(lines) + '\n')

    def product(self):
        return uninstall.products(self.directory)[0]

    def run_remove(self, launch):
        with patch('plugg.uninstall.core.run_process', side_effect=launch) as run, \
                patch('plugg.vendors.applications', return_value=[]), \
                patch('plugg.uninstall.time.sleep'), \
                patch('plugg.uninstall.time.monotonic', side_effect=range(1000)), \
                patch('plugg.core.probe') as probe:
            result = uninstall.remove(self.store, self.job, self.product()['id'])
        probe.assert_not_called()
        return result, run

    def test_expanded_registry_string_and_msi_product_code(self):
        entry, = vendors.uninstall_entries(self.directory)
        self.assertEqual(entry['uninstallstring'], 'MsiExec.exe /I' + CODE)
        product = self.product()
        self.assertEqual(product['command'], ['msiexec', '/x', CODE.lower(), '/qn', '/norestart'])
        self.assertTrue(product['quiet'])

    def test_hkcu_wow64_and_msi_without_flag_are_found(self):
        self.write_registry([])
        self.write_registry([('Test', {'DisplayName': 'Other', 'SystemComponent': 1}),
                             (CODE, {'DisplayName': 'Plini', 'UninstallString': 'MsiExec.exe /I' + CODE})],
                            hive='user.reg')
        product = self.product()
        self.assertEqual(product['hive'], 'user.reg')
        self.assertEqual(product['command'][0], 'msiexec')

    def test_shared_support_and_hidden_components_are_not_offered(self):
        entries = []
        for i, values in enumerate(({'DisplayName': 'PACE License Support'},
                                    {'DisplayName': 'iLok License Manager'},
                                    {'DisplayName': 'Microsoft Visual C++ Runtime'},
                                    {'DisplayName': 'Internal', 'SystemComponent': 1},
                                    {'DisplayName': 'Internal child', 'ParentKeyName': 'suite'},
                                    {'DisplayName': 'No removal', 'NoRemove': 1})):
            entries.append((CODE[:-2] + str(i) + '}', dict(values, WindowsInstaller=1)))
        self.write_registry(entries)
        self.assertEqual(uninstall.products(self.directory), [])

    def test_exe_uses_exact_vendor_arguments_and_prefers_registered_quiet_command(self):
        program = self.directory / 'prefix/drive_c/Program Files/Vendor/uninstall.exe'
        program.parent.mkdir(parents=True)
        program.touch()
        self.write_registry([('Vendor', {'DisplayName': 'Vendor Product',
                                         'UninstallString': r'"C:\Program Files\Vendor\uninstall.exe" /remove',
                                         'QuietUninstallString': r'"C:\Program Files\Vendor\uninstall.exe" /remove /quiet'})])
        self.assertEqual(self.product()['command'], [str(program), '/remove', '/quiet'])
        self.assertTrue(self.product()['quiet'])

    def test_shells_external_paths_and_missing_executables_are_not_run(self):
        for command in ('cmd.exe /c del stuff', r'Z:\tmp\uninstall.exe',
                        r'C:\missing.exe', r'C:\..\..\outside.exe'):
            with self.subTest(command=command):
                self.write_registry([('Vendor', {'DisplayName': 'Product', 'UninstallString': command})])
                self.assertEqual(uninstall.products(self.directory), [])

    def test_windows_arguments_roundtrip_preserves_paths_quotes_and_empty_arguments(self):
        args = [r'C:\Program Files\Vendor\uninstall.exe', '', '/DIR=C:\\Test Folder\\',
                'a"b', r'back\slash', 'literal $HOME; $(command)']
        self.assertEqual(uninstall.windows_arguments(subprocess.list2cmdline(args)), args)

    def test_success_uses_existing_launcher_and_requires_registration_to_disappear(self):
        def launch(args, *_, **kwargs):
            self.assertEqual(args[0], self.directory / 'launch-full-proton')
            self.assertEqual(args[1:6], ['msiexec', '/x', CODE.lower(), '/qn', '/norestart'])
            self.assertIn('/l*v', args)
            self.assertEqual(kwargs['timeout'], 600)
            self.write_registry([])
            return 0
        result, _ = self.run_remove(launch)
        self.assertEqual(result['name'], 'Archetype Plini X')
        self.assertEqual(json.loads((self.directory / 'helper-state.json').read_text())['status'], 'ready')

    def test_zero_exit_with_product_still_registered_is_not_success(self):
        with self.assertRaisesRegex(core.HostError, 'cancelled or did not finish'):
            self.run_remove(lambda *_args, **_kw: 0)

    def test_changed_metadata_does_not_look_like_successful_removal(self):
        def launch(*args, **kwargs):
            self.write_registry([(CODE, {'DisplayName': 'Changed Name', 'WindowsInstaller': 1})])
            return 0
        with self.assertRaisesRegex(core.HostError, 'did not finish'):
            self.run_remove(launch)

    def test_failure_and_cancellation_leave_actionable_status(self):
        for failure in (core.HostError('timed out'), KeyboardInterrupt()):
            with self.subTest(failure=type(failure)):
                def launch(*args, **kwargs):
                    raise failure
                with self.assertRaises(core.HostError):
                    self.run_remove(launch)
                state = json.loads((self.directory / 'helper-state.json').read_text())
                self.assertEqual(state['status'], 'needs_attention')
                self.assertIn('uninstall', state['message'].lower())

    def test_changed_registration_and_busy_environment_refuse_before_launch(self):
        identity = self.product()['id']
        with patch('plugg.core.run_process') as run, patch('plugg.vendors.applications', return_value=[123]):
            with self.assertRaisesRegex(core.HostError, 'Close'):
                uninstall.remove(self.store, self.job, identity)
        run.assert_not_called()
        self.write_registry([])
        with patch('plugg.core.run_process') as run, patch('plugg.vendors.applications', return_value=[]):
            with self.assertRaisesRegex(core.HostError, 'record changed'):
                uninstall.remove(self.store, self.job, identity)
        run.assert_not_called()

    def test_guard_and_operation_lock_refuse_before_launch(self):
        with patch('plugg.licensing.guard', side_effect=core.HostError('identity changed')), \
                patch('plugg.core.run_process') as run:
            with self.assertRaisesRegex(core.HostError, 'identity changed'):
                uninstall.remove(self.store, self.job, self.product()['id'])
        run.assert_not_called()
        with core.lock(self.directory / 'helper.lock'), patch('plugg.core.run_process') as run:
            with self.assertRaisesRegex(core.HostError, 'already running'):
                uninstall.remove(self.store, self.job, self.product()['id'])
        run.assert_not_called()
        self.assertIn('uninstall_product', licensing.IN_PLACE)

    def test_outside_and_linked_environments_are_refused(self):
        for identity in ('../elsewhere', '.', '..', '/tmp'):
            with self.assertRaises(core.HostError):
                uninstall.environment(self.store, identity)
        (self.store.root / 'environments/linked').symlink_to(self.directory)
        with self.assertRaises(core.HostError):
            uninstall.environment(self.store, 'linked')

    def test_cancel_stops_the_launched_process_and_releases_the_environment_lock(self):
        # Exercise the actual CLI and process-group cleanup, with a synthetic
        # launcher that waits forever. No Wine or real plug-ins are involved.
        pidfile = self.root / 'child.pid'
        launcher = self.directory / 'launch-full-proton'
        launcher.write_text('#!' + sys.executable + '\nimport os, time\nfrom pathlib import Path\n'
                            + 'Path(' + repr(str(pidfile)) + ').write_text(str(os.getpid()))\n'
                            + 'time.sleep(60)\n')
        launcher.chmod(0o700)
        command = [sys.executable, '-m', 'plugg', '--data', str(self.store.root), 'uninstall',
                   '--environment', self.job, '--product', self.product()['id']]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            try:
                deadline = time.monotonic() + 10
                while not pidfile.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(pidfile.exists(), 'the fake uninstaller must start')
                process.send_signal(signal.SIGINT)
                _, error = process.communicate(timeout=10)
                self.assertNotEqual(process.returncode, 0)
                self.assertIn('Removal may be incomplete', error)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pidfile.read_text()), 0)
        with core.lock(self.directory / 'helper.lock', blocking=False):
            pass
        self.assertEqual(len(uninstall.products(self.directory)), 1)

    def test_removal_retires_only_missing_modules_across_shared_environment_jobs(self):
        module = self.directory / 'prefix/drive_c/removed.vst3'
        other = self.directory / 'prefix/drive_c/kept.vst3'
        other.touch()
        rows = [{'id': 'missing', 'env_id': self.job, 'status': 'ready', 'module': str(module), 'name': 'Removed'},
                {'id': 'kept', 'env_id': self.job, 'status': 'ready', 'module': str(other), 'name': 'Kept'},
                {'id': 'elsewhere', 'env_id': 'other', 'status': 'ready', 'module': str(module), 'name': 'Other'}]
        # The helper job and environment IDs need not be identical.
        with patch.object(self.store, 'job', return_value={'env_id': self.job}), \
                patch.object(self.store, 'plugins', return_value=rows), patch('plugg.core.forget_plugin') as forget:
            self.assertEqual(vendors.retire_uninstalled(self.store, 'helper-job'), ['Removed'])
        forget.assert_called_once_with(self.store, 'missing')


if __name__ == '__main__':
    unittest.main()
