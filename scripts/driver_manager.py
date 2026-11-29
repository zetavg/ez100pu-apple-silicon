#!/usr/bin/env python3
"""Validate and transact a local driver bundle. No downloads or build commands."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import plistlib
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile

NAME = 'ifd-ez.bundle'
FILES = {'Contents/Info.plist', 'Contents/MacOS/libccid.dylib',
         'Contents/_CodeSignature/CodeResources'}
DIRS = {'Contents', 'Contents/MacOS', 'Contents/_CodeSignature'}
DRIVERS = Path('/usr/local/libexec/SmartCardServices/drivers')
STATE = Path('/private/var/db/ez100pu-apple-silicon')


def digest(path):
    with path.open('rb') as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
        return h.hexdigest()


def bundle_hashes(bundle):
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError('Bundle must be a real directory')
    seen = set()
    for path in bundle.rglob('*'):
        rel = path.relative_to(bundle).as_posix()
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode) and rel in DIRS:
            continue
        if not stat.S_ISREG(mode) or rel not in FILES:
            raise ValueError('Unexpected bundle entry: ' + rel)
        seen.add(rel)
    if seen != FILES:
        raise ValueError('Bundle is incomplete')
    return {name: digest(bundle / name) for name in sorted(FILES)}


def manifest_hashes(manifest):
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError('Manifest must be a regular file')
    result = {}
    for line in manifest.read_text().splitlines():
        match = re.fullmatch(r'([a-f0-9]{64})  ifd-ez\.bundle/(.+)', line)
        if not match or match[2] not in FILES or match[2] in result:
            raise ValueError('Invalid checksum manifest')
        result[match[2]] = match[1]
    if set(result) != FILES:
        raise ValueError('Manifest must cover exactly the three bundle files')
    return result


def verify_payload(bundle, expected):
    if bundle_hashes(bundle) != expected:
        raise ValueError('Bundle checksum mismatch')
    plist = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
    if (plist.get('CFBundleIdentifier') != 'fr.apdu.ccid.ezIFD'
            or plist.get('CFBundleExecutable') != 'libccid.dylib'
            or plist.get('ifdVendorID') != ['0x0CA6']
            or plist.get('ifdProductID') != ['0x0010']):
        raise ValueError('Unexpected bundle identity or USB device match')


def macos_verify(bundle):
    for path in [bundle, *bundle.rglob('*')]:
        attributes = subprocess.run(['/usr/bin/xattr', str(path.absolute())],
                                    check=True, capture_output=True, text=True).stdout.splitlines()
        if 'com.apple.quarantine' in attributes:
            raise ValueError('Quarantined input; review it or build locally first')
    subprocess.run(['/usr/bin/lipo', str(bundle / 'Contents/MacOS/libccid.dylib'),
                    '-verify_arch', 'arm64'], check=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict',
                    str(bundle)], check=True)


class DeferredSignals:
    """Record cancellation while filesystem changes and rollback are in progress."""
    def __enter__(self):
        self.pending = None
        self.previous = {}
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.previous[signum] = signal.signal(signum, self.record)
        return self

    def record(self, signum, frame):
        self.pending = signum

    def __exit__(self, kind, value, traceback):
        for signum, handler in self.previous.items():
            signal.signal(signum, handler)
        if kind is None and self.pending is not None:
            raise InterruptedError('Cancellation received; the transaction reached a safe boundary before stopping')


@contextmanager
def locked_operation(manager):
    with DeferredSignals():
        lock = manager.state / 'lock'
        lock.mkdir(mode=0o700)
        try:
            yield
        finally:
            if manager.recovery_incomplete:
                print('Recovery incomplete; lock retained at: ' + str(lock), file=sys.stderr)
            else:
                lock.rmdir()


class Manager:
    def __init__(self, drivers=DRIVERS, state=STATE, anchor=Path('/'), uid=0,
                 verify=macos_verify):
        self.drivers, self.state = drivers, state
        self.anchor, self.uid, self.verify = anchor, uid, verify
        self.target = drivers / NAME
        self.vendor = drivers / 'ezusb.bundle'
        self.receipt = state / 'active.json'
        self.recovery_incomplete = False

    def secure_dir(self, path):
        path.relative_to(self.anchor)
        current = self.anchor
        for part in path.relative_to(self.anchor).parts:
            current /= part
            if not current.exists() and not current.is_symlink():
                current.mkdir(mode=0o755)
                current.chmod(0o755)  # Preserve traversal under the private-state umask.
            st = current.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != self.uid or st.st_mode & 0o022:
                raise ValueError('Unsafe directory ownership, permissions or symlink: ' + str(current))

    def backup_path(self, value):
        if value is None:
            return None
        path = self.state / value
        if (len(Path(value).parts) != 2
                or not re.fullmatch(r'transaction-[a-zA-Z0-9_]+', Path(value).parts[0])
                or Path(value).parts[1] not in {NAME, 'ezusb.bundle'}):
            raise ValueError('Invalid backup receipt')
        if path.is_symlink() or not path.is_dir():
            raise ValueError('Missing or unsafe backup: ' + str(path))
        return path

    def active(self):
        if not self.receipt.exists():
            return None
        st = self.receipt.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != self.uid or st.st_mode & 0o022:
            raise ValueError('Unsafe install receipt')
        data = json.loads(self.receipt.read_text())
        self.backup_path(data['original_driver'])
        self.backup_path(data['original_vendor'])
        verify_payload(self.target, data['hashes'])
        return data

    def write_receipt(self, data):
        fd, name = tempfile.mkstemp(prefix='receipt-', dir=self.state)
        with os.fdopen(fd, 'w') as out:
            json.dump(data, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, self.receipt)

    def install(self, source, hashes):
        verify_payload(source, hashes)
        self.verify(source)
        previous = self.active()
        tx = Path(tempfile.mkdtemp(prefix='transaction-', dir=self.state))
        staged = tx / 'staged.bundle'
        shutil.copytree(source, staged, symlinks=True)
        verify_payload(staged, hashes)  # Check the root-owned snapshot too.
        self.verify(staged)
        for path in [staged, *staged.rglob('*')]:
            path.chmod(0o755 if path.is_dir() or path.name == 'libccid.dylib' else 0o644)
        data = previous.copy() if previous else {
            'original_driver': None, 'original_vendor': None}
        moved = []
        deployed = False
        self.recovery_incomplete = True
        try:
            for target, key in [(self.target, 'original_driver'), (self.vendor, 'original_vendor')]:
                if target.is_symlink() or (target.exists() and not target.is_dir()):
                    raise ValueError('Refusing unexpected existing driver: ' + str(target))
                if target.exists():
                    backup = tx / target.name
                    target.rename(backup)
                    moved.append((target, backup))
                    if previous is None:
                        data[key] = backup.relative_to(self.state).as_posix()
            staged.rename(self.target)
            deployed = True
            data['hashes'] = hashes
            self.write_receipt(data)
        except BaseException:
            if deployed:
                self.target.rename(tx / 'failed.bundle')
            for target, backup in reversed(moved):
                backup.rename(target)
            self.recovery_incomplete = False
            raise
        self.recovery_incomplete = False
        return tx

    def uninstall(self):
        data = self.active()
        if data is None:
            raise ValueError('No managed installation receipt; no files were changed')
        originals = [(self.target, self.backup_path(data['original_driver'])),
                     (self.vendor, self.backup_path(data['original_vendor']))]
        if originals[1][1] is not None and (self.vendor.exists() or self.vendor.is_symlink()):
            raise ValueError('Vendor path is occupied; refusing to overwrite it')
        tx = Path(tempfile.mkdtemp(prefix='transaction-', dir=self.state))
        removed = tx / NAME
        restored = []
        displaced = False
        self.recovery_incomplete = True
        try:
            self.target.rename(removed)
            displaced = True
            for target, backup in originals:
                if backup is not None:
                    backup.rename(target)
                    restored.append((target, backup))
            self.receipt.rename(tx / 'inactive.json')
        except BaseException:
            for target, backup in reversed(restored):
                target.rename(backup)
            if displaced:
                removed.rename(self.target)
            self.recovery_incomplete = False
            raise
        self.recovery_incomplete = False
        return tx


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for action in ('check', 'install'):
        command = actions.add_parser(action)
        command.add_argument('--artifact-dir', type=Path, required=True,
                             help='Directory containing the bundle, SHA256SUMS and BUILD-INFO.json')
    actions.add_parser('uninstall')
    return parser, parser.parse_args(argv)


def main():
    parser, args = parse_args()
    if sys.platform != 'darwin' or os.uname().machine != 'arm64':
        parser.error('Native Apple Silicon macOS is required')
    hashes = None
    if args.action != 'uninstall':
        bundle = args.artifact_dir / NAME
        hashes = manifest_hashes(args.artifact_dir / 'SHA256SUMS')
        verify_payload(bundle, hashes)
        sys.dont_write_bytecode = True
        metadata_script = Path(__file__).resolve().with_name('artifact_metadata.py')
        spec = importlib.util.spec_from_file_location('artifact_metadata', metadata_script)
        metadata = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(metadata)
        metadata.validate_build(args.artifact_dir, hashes)
        macos_verify(bundle)
    if args.action == 'check':
        print('Artifact checks passed; no system files changed')
        return
    if os.geteuid() != 0:
        parser.error('Run install/uninstall with sudo')
    os.umask(0o077)
    manager = Manager()
    manager.secure_dir(manager.state)
    manager.state.chmod(0o700)
    manager.secure_dir(manager.drivers)
    with locked_operation(manager):
        tx = manager.install(bundle, hashes) if args.action == 'install' else manager.uninstall()
    print('Completed. Backups retained at: ' + str(tx))
    print('Unplug/replug the reader; reboot if macOS still uses the previous driver.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print('Error: ' + str(error), file=sys.stderr)
        sys.exit(1)
