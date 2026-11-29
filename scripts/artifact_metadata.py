#!/usr/bin/env python3
"""Record locally built artifact inputs, without claiming a publisher identity."""
import hashlib
import json
from pathlib import Path
import sys

SOURCE_COMMIT = '555d7eb5a6879df5673ebcdd11c24db586ccba29'
PATCH = Path(__file__).resolve().parent.parent / 'patches/0001-driver-bounds.patch'
LEGACY_HASH = 'ec169991b17f9bace8b99ae0eb5bbabc0668fb2930599394153e7bd86c429441'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def validate_build(artifact, hashes):
    metadata_path = artifact / 'BUILD-INFO.json'
    if metadata_path.is_symlink():
        raise ValueError('Build metadata must be a regular file')
    if hashes['Contents/MacOS/libccid.dylib'] == LEGACY_HASH:
        raise ValueError('Legacy prebuilt is retired; build the patched source first')
    try:
        metadata = json.loads(metadata_path.read_text())
    except FileNotFoundError as error:
        raise ValueError('Missing BUILD-INFO.json; build the patched source first') from error
    version = metadata.get('libusb_version', '')
    if not isinstance(version, str) or not version.replace('.', '').isdigit():
        raise ValueError('Invalid libusb version')
    if (metadata.get('source_commit') != SOURCE_COMMIT
            or metadata.get('patch_sha256') != sha(PATCH)
            or metadata.get('binary_sha256') != hashes['Contents/MacOS/libccid.dylib']
            or tuple(map(int, version.split('.'))) < (1, 0, 30)):
        raise ValueError('Build inputs do not match the reviewed source policy')


if __name__ == '__main__':
    artifact = Path(sys.argv[1])
    # Keep this entry point usable under isolated Python (-I).
    files = ['Contents/Info.plist', 'Contents/MacOS/libccid.dylib',
             'Contents/_CodeSignature/CodeResources']
    hashes = {name: sha(artifact / 'ifd-ez.bundle' / name) for name in files}
    (artifact / 'SHA256SUMS').write_text(''.join(
        f'{value}  ifd-ez.bundle/{name}\n' for name, value in sorted(hashes.items())))
    (artifact / 'BUILD-INFO.json').write_text(json.dumps({
        'source_commit': SOURCE_COMMIT, 'patch_sha256': sha(PATCH),
        'libusb_version': sys.argv[2],
        'binary_sha256': hashes['Contents/MacOS/libccid.dylib']}, indent=2) + '\n')
    validate_build(artifact, hashes)
