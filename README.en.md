[繁體中文](README.md) | **English**

# EZ100PU on Apple Silicon macOS

Expose a Castles EZ100PU (`0x0CA6:0x0010`) through macOS PCSC. This fork
adds [security backports](patches/README.md) to pinned
[ezIFD](https://github.com/drinkcat/ezIFD) source and protects installation and recovery.

**The legacy prebuilt is retired.** Files in `prebuilt/` are retained for provenance
and do not contain the C patches. The installer rejects that binary. Build the
patched source, or review a `patched-arm64-driver` artifact from a successful
macOS CI run before using it.

## Build and inspect

Requires native arm64 macOS, Python 3.9+, Xcode Command Line Tools, and Homebrew.
Physical M4 reader operation with these changes remains unverified.

```sh
git clone https://github.com/zetavg/ez100pu-apple-silicon.git
cd ez100pu-apple-silicon
git switch fix/security-hardening
./scripts/build-from-source.sh
```

Builds run without sudo in a unique temporary directory and preserve earlier
outputs. Missing Homebrew formulas require confirmation. An installed libusb
older than 1.0.30 is rejected; that release includes descriptor-parsing memory
safety and Darwin concurrency fixes ([ChangeLog](https://github.com/libusb/libusb/blob/v1.0.30/ChangeLog)).

Use the artifact path printed by the build:

```sh
./scripts/install.sh --check --artifact-dir /path/from/build/artifact
```

This check changes no system files and requires no sudo. It verifies the exact
file set, SHA-256, build metadata, USB match, arm64 architecture, and existing
code signature. Extra files, symlinks, quarantine, or failed validation stop it.

Metadata records the source commit, patch hash, libusb version, and binary hash.
It documents inputs; it is not a publisher attestation. Review and trust the
source from which you obtained the artifact. Toolchain and libusb versions can
vary, so the build does not promise bit-for-bit reproduction.

## Install

After reviewing the source and artifact:

```sh
sudo ./scripts/install.sh --artifact-dir /path/from/build/artifact
```

The installer validates inputs before system changes and revalidates the staged
root-managed snapshot. It rejects unsafe directory ownership, group/world write
permissions, and symlinked destinations. Existing project/vendor bundles are
moved to protected backups before replacement; handled failures attempt rollback.

| Path | Purpose |
| --- | --- |
| `/usr/local/libexec/SmartCardServices/drivers/ifd-ez.bundle` | Installed driver |
| `/usr/local/libexec/SmartCardServices/drivers/ezusb.bundle` | Moved to backup if present, to avoid a driver conflict |
| `/private/var/db/ez100pu-apple-silicon/` | Root-managed receipts, lock and backups |

The installer does not re-sign input, clear quarantine/other xattrs, or forcibly
restart daemons. Only the unprivileged build signs newly compiled output.
Reconnect the reader; reboot if macOS still uses the previous driver.

```sh
./scripts/verify.sh
```

Verification only enumerates the expected reader, without reading PINs,
certificates, or card contents, or printing other reader names. It does not test
the complete e-government website/card workflow.

## Uninstall and recovery

```sh
sudo ./scripts/uninstall.sh
```

Only a receipt-matching installation is removed. Original drivers from the first
installation are restored, including after repeated reinstalls. A modified
installed bundle, an occupied vendor restoration path, or a legacy installation
without a receipt causes a refusal instead of overwriting/deleting files.

Backups and the removed project bundle remain in the state directory for manual
review; the tool prints their locations. Uninstall removes the active driver,
not the retained recovery data. Do not delete backups while recovery may be needed.

Power loss, SIGKILL, and crashes cannot guarantee automatic rollback. Stale locks
are never broken automatically. See [recovery notes](docs/HOWTO.md).

## Checks and limits

```sh
python3 -m unittest discover -s tests -v
shellcheck scripts/*.sh
```

CI also applies the patch to the pinned source, checks C syntax and isolated
transport regressions, and builds/validates on macOS arm64. CI does not install
the driver or access reader hardware.

This is a focused backport, not an upgrade to all current CCID code. Later
concurrency/lifetime changes still need review, and physical Apple Silicon
validation remains necessary. It does not establish that every security issue
has been eliminated. See [patch provenance](patches/README.md).

## Sources and licenses

The driver is ezIFD/CCID under LGPL-2.1-or-later. Statically linked libusb is also
subject to its LGPL terms. Packaging/tools are MIT. [NOTICE.md](NOTICE.md) records
legacy provenance, modifications, and corresponding source. This project is not
affiliated with Castles, Apple, Chunghwa Telecom, HiCOS, or HiPKI.
