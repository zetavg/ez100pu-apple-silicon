# Build, installation, and recovery notes

See the [README](../README.en.md) for build, validation, installation, and removal
commands. This guide explains the source inputs, installation state, and recovery.

## What is built

The build checks out ezIFD commit
`555d7eb5a6879df5673ebcdd11c24db586ccba29`, verifies its PCSC submodule revisions,
and applies [the bundled patch](../patches/README.md) before compiling.
It links the installed Homebrew libusb static archive (minimum 1.0.30), escapes
the generated plist's email field, gives it the distinct bundle identifier
`fr.apdu.ccid.ezIFD`, and signs the new local bundle ad hoc.

Each build has a unique temporary directory. It is retained, with source and an
`artifact/` directory containing `ifd-ez.bundle`, `SHA256SUMS`, and `BUILD-INFO.json`.
The original prebuilt is neither replaced nor accepted by the new installer.
The precise toolchain and libusb versions may differ between builds.

## Read-only checks

`install.sh --check --artifact-dir PATH` validates a local artifact without
changing system files. `verify.sh` uses the installed bundle and Apple's PCSC
framework to enumerate the expected reader only. Neither reads a card/PIN.

The hardware has USB VID/PID `0x0CA6:0x0010`. You can independently check USB
presence with macOS System Information. Absence at that layer is not repaired by
replacing PCSC drivers.

The EZ100PU requires EZUSB protocol support; adding its identifier to Apple's
standard CCID driver is insufficient. It has different length encoding and an
ATR prefix. These differences are retained by the source patch.

## Installation state

State lives under `/private/var/db/ez100pu-apple-silicon/`:

| Entry | Meaning |
| --- | --- |
| `active.json` | Hashes of the managed installation and references to originals |
| `lock/` | Serializes installation/removal |
| `transaction-*/ifd-ez.bundle` | A preserved original, prior installation, or removed bundle |
| `transaction-*/ezusb.bundle` | A preserved vendor bundle |
| `transaction-*/failed.bundle` | A new bundle moved aside during handled rollback |
| `transaction-*/inactive.json` | Receipt retained after successful removal |

All transaction directories are private. Original drivers are moved, preserving
their contents and metadata; they are not recursively deleted. A repeated install
retains the first originals in the active receipt and archives intervening copies.
An error after moving a driver attempts to move it back. SIGINT (Ctrl-C),
SIGTERM, and SIGHUP are deferred until the transaction and any rollback reach a
safe boundary. If rollback fails, the lock is retained and its path is printed;
inspect the preserved state before attempting recovery.

## Recovery after interruption

Do not retry an interrupted installation by deleting directories or disabling
security checks. First ensure that no installation/removal process is running.
Keep the state directory and its transaction folders intact while inspecting:

1. Which bundle currently occupies each driver path?
2. Does `active.json` exist, and which originals does it reference?
3. Which transaction contains each displaced original and any `failed.bundle`?

A hard interruption can occur between directory renames or before receipt commit.
The program intentionally stops on a stale lock, missing receipt-matching bundle,
or occupied restoration path. Recovery then requires an administrator to review
those preserved directories and restore the intended original using same-volume
renames. Do not overwrite an occupied target. Remove a stale lock only after
recovery is complete and no process holds it.

Older installer versions deleted vendor drivers without retaining copies. This
version cannot recover files that were already deleted before it was installed.

## Verification boundary

macOS CI builds and validates artifacts without installing them. Linux tests use
only temporary directories and an in-memory transport. They cannot establish
real reader behavior, daemon reload behavior, or complete e-government service
compatibility. Physical Apple Silicon testing is still required before relying
on the patched driver.

Do not attach HiPKI debug logs to reports; they can contain card identifiers,
certificates, and PINs. The bundled verification command avoids those logs.
