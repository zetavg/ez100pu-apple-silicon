# Driver security backports

`0001-driver-bounds.patch` applies only to ezIFD commit
`555d7eb5a6879df5673ebcdd11c24db586ccba29`. It keeps the EZUSB byte order
and ATR prefix handling, and checks received sizes before subtracting or copying.
It also checks the fork-specific `CmdNull` response against the actual read size,
bounds transmit stack allocation, and validates the IFSC setter as well as the
card negotiation path.
The unchanged legacy binary is explicitly rejected by the installer.

The patch adapts the following maintained CCID fixes to the fork's older API:

| Upstream commit | Change |
| --- | --- |
| [bbb5327](https://github.com/LudovicRousseau/CCID/commit/bbb5327) | Check T=1 response size before removing framing |
| [3e78dbd](https://github.com/LudovicRousseau/CCID/commit/3e78dbd) | Reject empty ICCD response |
| [58a97a6](https://github.com/LudovicRousseau/CCID/commit/58a97a6) | Stop on inconsistent receive length |
| [2fbb75c](https://github.com/LudovicRousseau/CCID/commit/2fbb75c) | Require sufficient TLV output capacity |
| [7929e64](https://github.com/LudovicRousseau/CCID/commit/7929e64) | Check control inputs and action index |
| [eb14343](https://github.com/LudovicRousseau/CCID/commit/eb14343) | Bound ATR and escape payloads by received bytes |
| [a8701f9](https://github.com/LudovicRousseau/CCID/commit/a8701f9) | Check modify-PIN response size |
| [400794b](https://github.com/LudovicRousseau/CCID/commit/400794b) | Check USB slot index |
| [708ba3f](https://github.com/LudovicRousseau/CCID/commit/708ba3f) | Reject reserved T=1 IFSC value |
| [d1f1851](https://github.com/LudovicRousseau/CCID/commit/d1f1851) | Reject too-short ICCD response |
| [210cc31](https://github.com/LudovicRousseau/CCID/commit/210cc31) | Bound variable control allocation |
| [97e897d](https://github.com/LudovicRousseau/CCID/commit/97e897d) | Bound multi-slot interrupt representation |

The CmdPowerOn changes in `ba4775a` / `1c3957a` were already incorporated in the
fork. Serial-driver fixes are outside the USB-only build; the build script does
not enable a serial target. This is a focused backport, not an upgrade of the
entire fork to current CCID. Further review of concurrency/lifetime changes and
physical Apple Silicon reader testing remain necessary; neither a checksum nor
an ad-hoc signature establishes that every security issue has been eliminated.

Source: [CCID maintainer's security-fix note](https://blog.apdu.fr/posts/2026/08/security-issues-reported-by-an-ai-tool-in-ccid-driver/).
The patch retains the LGPL-2.1-or-later license of the modified source files.
