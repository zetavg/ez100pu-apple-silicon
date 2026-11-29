#!/usr/bin/env python3
"""Check the pinned patched C source in temporary files; never open USB devices.

Usage: python3 tests/check_driver_source.py EZIFD_CHECKOUT LIBUSB_HEADER_DIRECTORY
The ezIFD checkout must have its pinned PCSC submodule initialized.
This uses a minimal Linux configuration, not the macOS configure/link toolchain.
"""
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = '555d7eb5a6879df5673ebcdd11c24db586ccba29'
PCSC_PIN = '549922c1355fdd1e85eb0a952fefda7bb96e286a'


def main():
    source, libusb_headers = map(lambda arg: Path(arg).resolve(), sys.argv[1:])
    pcsc = source / 'PCSC'
    if subprocess.check_output(['git', '-C', str(pcsc), 'rev-parse', 'HEAD']).decode().strip() != PCSC_PIN:
        raise ValueError('PCSC submodule is not at the pinned revision')
    archive = subprocess.check_output(['git', '-C', str(source), 'archive', PIN])
    with tempfile.TemporaryDirectory(prefix='ez100pu-c-tests-') as td:
        work = Path(td)
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            for entry in files.getmembers():
                if entry.isfile():
                    path = Path(entry.name)
                    if path.is_absolute() or '..' in path.parts:
                        raise ValueError('Unexpected archive path')
                    out = work / path
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(files.extractfile(entry).read())
        subprocess.run(['git', 'apply', '--check', str(ROOT / 'patches/0001-driver-bounds.patch')], cwd=work, check=True)
        subprocess.run(['git', 'apply', str(ROOT / 'patches/0001-driver-bounds.patch')], cwd=work, check=True)
        include = work / 'test-include'
        include.mkdir()
        (include / 'pcsclite.h').write_text((pcsc / 'src/PCSC/pcsclite.h.in').read_text().replace('@VERSION@', 'test'))
        features = ['HAVE_STDIO_H', 'HAVE_STDLIB_H', 'HAVE_STRING_H', 'HAVE_ERRNO_H',
                    'HAVE_UNISTD_H', 'HAVE_ARPA_INET_H', 'HAVE_CTYPE_H', 'HAVE_PTHREAD',
                    'HAVE_STDINT_H', 'HAVE_STDBOOL_H', 'HAVE_SYS_TIME_H', 'ENABLE_EZUSB',
                    'HAVE_VISIBILITY', 'HAVE_CONFIG_H', 'HAVE_SYS_TYPES_H', 'HAVE_STDDEF_H']
        (include / 'config.h').write_text(''.join(f'#define {name} 1\n' for name in features)
            + '#define CCID_DRIVER_MAX_READERS 16\n#define PCSCLITE_HP_DROPDIR "/unused"\n'
            + '#define PACKAGE_VERSION "1.5.5"\n#define VERSION "1.5.5"\n#define BUNDLE "ifd-ez.bundle"\n')
        flags = ['-std=gnu11', '-DHAVE_CONFIG_H', '-I' + str(include), '-I' + str(work / 'src'),
                 '-I' + str(pcsc / 'src'), '-I' + str(pcsc / 'src/PCSC'), '-I' + str(libusb_headers)]
        subprocess.run(['cc', '-fsyntax-only', *flags, 'src/commands.c', 'src/ifdhandler.c',
                        'src/ccid_usb.c', 'src/openct/proto-t1.c'], cwd=work, check=True)
        executable = work / 'regression-tests'
        subprocess.run(['cc', '-O1', '-ffunction-sections', '-fdata-sections', '-DNO_LOG',
                        '-fsanitize=address,undefined', *flags,
                        'src/commands.c', 'src/openct/proto-t1.c', 'src/openct/checksum.c',
                        str(ROOT / 'tests/driver_bounds.c'), '-Wl,--gc-sections', '-o', str(executable)],
                       cwd=work, check=True)
        subprocess.run([str(executable)], check=True)
    print('Patched-source syntax and isolated driver regression checks passed.')


if __name__ == '__main__':
    main()
