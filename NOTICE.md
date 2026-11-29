# NOTICE — provenance, third-party licenses, and modifications

This file documents where the code in this repository comes from, what was
changed, and the licenses that apply. It exists to comply with the
redistribution terms of the bundled open-source components (notably the
LGPL-2.1 requirement to give notice of the source and of modifications) and to
be transparent about the prebuilt binary.

Nothing in this repository contains proprietary code from Castles Technology,
Chunghwa Telecom (中華電信), HiCOS, or Apple. The only references to those
products are names used descriptively to state hardware/software compatibility
(nominative use).

---

## 1. The prebuilt driver (`prebuilt/ifd-ez.bundle`)

The driver is a compiled build of **ezIFD**, an open-source fork of the **CCID**
driver that adds support for Castles EZUSB / EZ100PU readers.

| Component | Upstream | Pinned commit | License |
|-----------|----------|---------------|---------|
| ezIFD (CCID fork) | https://github.com/drinkcat/ezIFD | `555d7eb5a6879df5673ebcdd11c24db586ccba29` (2024-04-14) | LGPL-2.1 |
| PCSC (submodule, headers only) | https://github.com/LudovicRousseau/PCSC | `549922c1355fdd1e85eb0a952fefda7bb96e286a` | BSD-3-Clause |
| PCSC-contrib (submodule) | https://github.com/LudovicRousseau/PCSC-contrib | `deebf6fca223d799b19de3c359697bed7b694bf0` | — |
| libusb (statically linked) | https://github.com/libusb/libusb | v1.0.29 | LGPL-2.1 |

**Corresponding source (LGPL-2.1 §4):** the complete source for the driver is
the ezIFD repository at the pinned commit above, plus libusb v1.0.29. Both are
publicly available at the URLs listed. The legacy binary is retained for provenance and is rejected by the installer.
The current build script applies the patches described below and uses an
installed libusb version of at least 1.0.30; it does not reproduce that legacy
binary byte-for-byte.

**Relinking (LGPL-2.1 §6, static libusb):** because libusb is statically linked
into the driver, and both the driver and libusb are LGPL-2.1, you may obtain the
above sources and rebuild/relink a modified version. The current build path
is `scripts/build-from-source.sh`; it uses the pinned driver base plus the
patches in this repository, and the installed Homebrew libusb static archive.

**Integrity:** SHA-256 checksums of the shipped bundle are in
`prebuilt/SHA256SUMS`. Verify with:

```sh
cd prebuilt && shasum -a 256 -c SHA256SUMS
```

## 2. Modifications made in this repository

The retained original binary has three packaging changes: escaping its generated
plist's email field, using bundle identifier `fr.apdu.ccid.ezIFD`, and applying an
ad-hoc signature. The retained binary remains unchanged.

**New source builds are modified.** `patches/0001-driver-bounds.patch` is applied
to the pinned ezIFD base before compilation. It backports upstream CCID bounds
checks and adds fork-specific size checks. [patches/README.md](patches/README.md)
links the originating fixes and explains the adaptation. These source
modifications remain LGPL-2.1-or-later, as do their source files. The generated
plist receives the same XML/identifier packaging changes; only the unprivileged
build signs the newly compiled bundle.

New artifact directories include SHA-256 checksums and `BUILD-INFO.json` recording
the source base, patch SHA-256, libusb version, and driver binary SHA-256.
Corresponding source consists of the pinned ezIFD/PCSC sources, the patch shipped in this repository, and the exact libusb version named by that artifact. The legacy table
above describes only the retained original binary, not new builds. Toolchain
versions may vary; metadata and an ad-hoc signature are not publisher attestation.

The installer verifies a local artifact, rejects the legacy binary, and moves
existing drivers to protected backups. It does not re-sign inputs or clear
quarantine. Installation/removal and recovery details are in the README.

## 3. Licenses

- The **driver binary** (`prebuilt/ifd-ez.bundle`) is distributed under the
  **LGPL-2.1** — see `licenses/LGPL-2.1.txt`. This is the license of ezIFD/CCID
  and of libusb.
- The **packaging in this repository** (scripts, documentation, installer) is
  distributed under the **MIT license** — see `LICENSE`.

## 4. Trademarks

"Castles" and "EZ100PU" are trademarks of Castles Technology Co., Ltd.
"HiCOS", "HiPKI", and related marks are trademarks of Chunghwa Telecom Co., Ltd.
"Apple", "macOS", and "Apple Silicon" are trademarks of Apple Inc.
These names are used only to identify the hardware and software this driver is
compatible with. This project is **not affiliated with, authorized by, or
endorsed by** any of those companies.

## 5. Disclaimer of warranty and liability

This software is provided "AS IS", without warranty of any kind, express or
implied. It installs a third-party driver into a system security path and is
used with digital-certificate hardware (e.g. Taiwan 自然人憑證) that can carry
legal weight. **Use it at your own risk.** The authors and contributors are not
liable for any damage, data loss, failed or invalid digital signatures, or any
other loss arising from its use. Verify the integrity of the prebuilt binary
(section 1) or build from source (section 1) if you have any doubt. If a
correct and legally-reliable digital signature matters to you, independently
verify results through official channels.

This document is not legal advice.
