[繁體中文](README.md) | **English**

<p align="center">
  <img src="docs/images/ez100pu-reader-banner.jpg" alt="Castles EZ100PU smart-card reader and packaging" width="640">
</p>

# EZ100PU on Apple Silicon macOS

Expose a Castles EZ100PU (`0x0CA6:0x0010`) through macOS PCSC. The driver includes [security backports](patches/README.md) to pinned
[ezIFD](https://github.com/drinkcat/ezIFD) source and protects installation and recovery.

**The historical binary in `prebuilt/` is unsupported for installation.** Files in `prebuilt/` are retained for provenance
and do not contain the C patches. The installer rejects that binary. Build the
patched source, or review a `driver-macos-arm64` artifact from a successful
macOS CI run before using it.

## Build and inspect

Requires native arm64 macOS, Python 3.9+, Xcode Command Line Tools, and Homebrew.
Automated validation covers macOS arm64 builds, artifact checks, and isolated
regression tests. Physical reader and website workflows require separate validation.

Obtain a checkout of the repository you use, then run from its root directory:

```sh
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

## Website components and troubleshooting

This project provides the reader driver. Follow the service's official instructions
for installing separate components such as HiPKI Local Server; see the
[MOICA component download page](https://moica.nat.gov.tw/rac_plugin.html).
Reader enumeration does not validate the website component, card, or certificate.

| Symptom | Suggested action |
| --- | --- |
| EZ100PU absent at the USB layer | Check the cable, port, and reader |
| Reader not enumerated after installation | Reconnect it; reboot if the daemon still uses the previous driver |
| Reader enumerates but the website cannot see it | Restart the website component and reload the page |
| Reader stops working after a HiCOS update | Check for a newly installed `ezusb.bundle`; reinstalling still requires an explicit artifact path |

Apple's driver directory is `/usr/libexec/SmartCardServices/drivers/`, protected
by SIP. This project uses the third-party driver directory and does not require
disabling SIP.

## Checks and limits

```sh
python3 -m unittest discover -s tests -v
shellcheck scripts/*.sh
```

CI also applies the patch to the pinned source, checks C syntax and isolated
transport regressions, and builds/validates on macOS arm64. CI does not install
the driver or access reader hardware.

The driver uses ezIFD's CCID 1.5.5 source base plus the backports in `patches/`;
it does not include all subsequent CCID changes. Later
concurrency/lifetime changes still need review, and physical Apple Silicon
validation remains necessary. It does not establish that every security issue
has been eliminated. See [patch provenance](patches/README.md).

## Sources and licenses

The driver is ezIFD/CCID under LGPL-2.1-or-later. Statically linked libusb is also
subject to its LGPL terms. The driver authors are Nicolas Boichat (drinkcat) and Ludovic Rousseau.
Packaging/tools are MIT. [NOTICE.md](NOTICE.md) records
legacy provenance, modifications, and corresponding source. This project is not
affiliated with Castles, Apple, Chunghwa Telecom, HiCOS, or HiPKI.
