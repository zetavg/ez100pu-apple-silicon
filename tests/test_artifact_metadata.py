import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('artifact_metadata', ROOT / 'scripts/artifact_metadata.py')
meta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(meta)


class ArtifactTests(unittest.TestCase):
    def test_legacy_prebuilt_is_retired(self):
        with self.assertRaisesRegex(ValueError, 'Legacy prebuilt'):
            meta.validate_build(ROOT / 'prebuilt', {'Contents/MacOS/libccid.dylib': meta.LEGACY_HASH})

    def test_built_metadata_roundtrip_and_changed_policy_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            artifact = Path(td)
            for name in ['Contents/Info.plist', 'Contents/MacOS/libccid.dylib',
                         'Contents/_CodeSignature/CodeResources']:
                path = artifact / 'ifd-ez.bundle' / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture')
            subprocess.run([sys.executable, '-I', '-S', str(ROOT / 'scripts/artifact_metadata.py'),
                            str(artifact), '1.0.30'], check=True)
            hashes = {'Contents/MacOS/libccid.dylib': meta.sha(artifact / 'ifd-ez.bundle/Contents/MacOS/libccid.dylib')}
            meta.validate_build(artifact, hashes)
            path = artifact / 'BUILD-INFO.json'
            data = json.loads(path.read_text())
            for field, bad_value in [('source_commit', 'old'), ('patch_sha256', 'old'),
                                     ('libusb_version', '1.0.29'), ('binary_sha256', 'changed')]:
                changed = dict(data, **{field: bad_value})
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    meta.validate_build(artifact, hashes)

    def test_missing_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, 'Missing BUILD-INFO'):
                meta.validate_build(Path(td), {'Contents/MacOS/libccid.dylib': '0' * 64})
