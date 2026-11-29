"""Filesystem tests use temporary directories only, never macOS system paths."""
import importlib.util
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('driver_manager', Path(__file__).resolve().parents[1] / 'scripts/driver_manager.py')
dm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dm)


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.source = root / 'source' / dm.NAME
        for name in dm.FILES:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'fixture')
        (self.source / 'Contents/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleIdentifier': 'fr.apdu.ccid.ezIFD',
            'CFBundleExecutable': 'libccid.dylib',
            'ifdVendorID': ['0x0CA6'], 'ifdProductID': ['0x0010']}))
        self.hashes = dm.bundle_hashes(self.source)
        self.manager = dm.Manager(root / 'drivers', root / 'state', root,
                                  os.geteuid(), verify=lambda _: None)
        self.manager.secure_dir(self.manager.drivers)
        self.manager.secure_dir(self.manager.state)

    def test_install_reinstall_uninstall_restores_originals(self):
        for target in [self.manager.target, self.manager.vendor]:
            target.mkdir()
            (target / 'original').write_text(target.name)
        self.manager.install(self.source, self.hashes)
        self.manager.install(self.source, self.hashes)
        self.manager.uninstall()
        for target in [self.manager.target, self.manager.vendor]:
            self.assertEqual((target / 'original').read_text(), target.name)

    def test_cancellation_after_rename_is_deferred_until_commit(self):
        rename = Path.rename
        for signum in (dm.signal.SIGINT, dm.signal.SIGTERM, dm.signal.SIGHUP):
            def interrupt_deployment(path, target):
                result = rename(path, target)
                if path.name == 'staged.bundle':
                    dm.signal.raise_signal(signum)
                return result
            with self.subTest(signal=signum, operation='install'):
                with self.assertRaises(InterruptedError):
                    with dm.locked_operation(self.manager), patch.object(Path, 'rename', interrupt_deployment):
                        self.manager.install(self.source, self.hashes)
                self.assertEqual(self.manager.active()['hashes'], self.hashes)
                self.assertFalse((self.manager.state / 'lock').exists())
            def interrupt_removal(path, target):
                result = rename(path, target)
                if path in (self.manager.target, self.manager.receipt):
                    dm.signal.raise_signal(signum)
                return result
            with self.subTest(signal=signum, operation='uninstall'):
                with self.assertRaises(InterruptedError):
                    with dm.locked_operation(self.manager), patch.object(Path, 'rename', interrupt_removal):
                        self.manager.uninstall()
                self.assertFalse(self.manager.target.exists())
                self.assertFalse(self.manager.receipt.exists())
                self.assertFalse((self.manager.state / 'lock').exists())

    def test_failed_rollback_retains_lock(self):
        self.manager.install(self.source, self.hashes)
        rename = Path.rename
        def fail_rollback(path, target):
            if path.name == dm.NAME and target == self.manager.target:
                raise OSError('cannot restore displaced driver')
            return rename(path, target)
        with self.assertRaises(OSError):
            with dm.locked_operation(self.manager), patch.object(Path, 'rename', fail_rollback), \
                    patch.object(self.manager, 'write_receipt', side_effect=OSError('receipt failure')):
                self.manager.install(self.source, self.hashes)
        self.assertTrue(self.manager.recovery_incomplete)
        self.assertTrue((self.manager.state / 'lock').is_dir())

    def test_reinstall_preserves_original_vendor_absence(self):
        self.manager.install(self.source, self.hashes)
        self.manager.vendor.mkdir()
        (self.manager.vendor / 'later').write_text('vendor update')
        tx = self.manager.install(self.source, self.hashes)
        self.assertIsNone(self.manager.active()['original_vendor'])
        self.manager.uninstall()
        self.assertFalse(self.manager.vendor.exists())
        self.assertEqual((tx / 'ezusb.bundle/later').read_text(), 'vendor update')

    def test_fresh_uninstall_leaves_no_driver(self):
        self.manager.install(self.source, self.hashes)
        self.manager.uninstall()
        self.assertFalse(self.manager.target.exists())

    def test_modified_source_rejected(self):
        (self.source / 'Contents/Info.plist').write_text('changed')
        with self.assertRaises(ValueError):
            self.manager.install(self.source, self.hashes)
        self.assertFalse(self.manager.target.exists())

    def test_extra_file_and_symlink_rejected(self):
        extra = self.source / 'unexpected'
        extra.write_text('extra')
        with self.assertRaises(ValueError):
            dm.bundle_hashes(self.source)
        extra.unlink()
        extra.symlink_to(self.source / 'Contents/Info.plist')
        with self.assertRaises(ValueError):
            dm.bundle_hashes(self.source)

    def test_modified_installed_driver_not_removed(self):
        self.manager.install(self.source, self.hashes)
        marker = self.manager.target / 'Contents/MacOS/libccid.dylib'
        marker.write_text('changed')
        with self.assertRaises(ValueError):
            self.manager.uninstall()
        self.assertEqual(marker.read_text(), 'changed')

    def test_receipt_failure_restores_drivers(self):
        self.manager.target.mkdir()
        (self.manager.target / 'original').write_text('keep')
        with patch.object(self.manager, 'write_receipt', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.manager.install(self.source, self.hashes)
        self.assertEqual((self.manager.target / 'original').read_text(), 'keep')

    def test_symlinked_destination_rejected(self):
        self.manager.target.symlink_to(self.source)
        with self.assertRaises(ValueError):
            self.manager.install(self.source, self.hashes)
        self.assertTrue(self.manager.target.is_symlink())

    def test_unsafe_parent_rejected(self):
        self.manager.drivers.chmod(0o777)
        with self.assertRaises(ValueError):
            self.manager.secure_dir(self.manager.drivers)

    def test_no_receipt_no_uninstall(self):
        self.manager.target.mkdir()
        with self.assertRaises(ValueError):
            self.manager.uninstall()
        self.assertTrue(self.manager.target.exists())

    def test_occupied_vendor_not_overwritten(self):
        self.manager.vendor.mkdir()
        self.manager.install(self.source, self.hashes)
        self.manager.vendor.mkdir()
        with self.assertRaises(ValueError):
            self.manager.uninstall()
        self.assertTrue(self.manager.target.exists())

    def test_cli_requires_an_explicit_artifact_for_check_and_install(self):
        import contextlib
        import io
        for action in ('check', 'install'):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                dm.parse_args([action])
            self.assertEqual(error.exception.code, 2)
            _, args = dm.parse_args([action, '--artifact-dir', str(self.source.parent)])
            self.assertEqual(args.artifact_dir, self.source.parent)

    def test_uninstall_does_not_accept_an_unused_artifact_option(self):
        import contextlib
        import io
        _, args = dm.parse_args(['uninstall'])
        self.assertEqual(args.action, 'uninstall')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            dm.parse_args(['uninstall', '--artifact-dir', str(self.source.parent)])

    def test_macos_attributes_are_queried_without_modifying_them(self):
        from types import SimpleNamespace
        with patch.object(dm.subprocess, 'run', return_value=SimpleNamespace(stdout='')) as run:
            dm.macos_verify(self.source)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertTrue(any(command[0] == '/usr/bin/lipo' and command[-2:] == ['-verify_arch', 'arm64'] for command in commands))
        self.assertTrue(any(command[:2] == ['/usr/bin/codesign', '--verify'] for command in commands))
        for command in commands:
            if command[0] == '/usr/bin/xattr':
                self.assertEqual(len(command), 2)

    def test_quarantined_input_is_rejected_before_signature_check(self):
        from types import SimpleNamespace
        with patch.object(dm.subprocess, 'run', return_value=SimpleNamespace(stdout='com.apple.quarantine\n')) as run:
            with self.assertRaisesRegex(ValueError, 'Quarantined input'):
                dm.macos_verify(self.source)
        self.assertEqual(run.call_count, 1)

    def test_driver_directory_is_traversable_under_private_umask(self):
        old_umask = os.umask(0o077)
        try:
            path = self.manager.drivers / 'new'
            self.manager.secure_dir(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        finally:
            os.umask(old_umask)

    def test_copy_changed_during_snapshot_rejected(self):
        import shutil
        copy = shutil.copytree
        def changed(source, destination, *args, **kwargs):
            result = copy(source, destination, *args, **kwargs)
            if Path(destination).name == 'staged.bundle':
                (Path(destination) / 'Contents/MacOS/libccid.dylib').write_text('changed')
            return result
        with patch.object(dm.shutil, 'copytree', side_effect=changed):
            with self.assertRaises(ValueError):
                self.manager.install(self.source, self.hashes)
        self.assertFalse(self.manager.target.exists())

    def test_manifest_rejects_duplicates_and_traversal(self):
        p = Path(self.tmp.name) / 'SHA256SUMS'
        for content in ['0' * 64 + '  ifd-ez.bundle/../other\n',
                        ('0' * 64 + '  ifd-ez.bundle/Contents/Info.plist\n') * 2]:
            p.write_text(content)
            with self.assertRaises(ValueError):
                dm.manifest_hashes(p)


if __name__ == '__main__':
    unittest.main()
