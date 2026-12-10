# NOTICE: the phone app's license

The nx2android phone app (the APK) is a combination of this project's own
code and of third-party components. This notice says which, and what the
app's license is. The repository's [NOTICE.md](../NOTICE.md) has the full
statement: the copyright holders, what the license covers, and the upstream
code this project continues.

## The license: GPL-3.0-or-later

The app is distributed under GPL-3.0-or-later, because that is the license of
the project's own code (see the repository's [LICENSE](../LICENSE)).

The app's native host carries no copyleft component beyond this repository's
own code: the LSFG pass is MIT-licensed, so the host is still
covered by the repository's license alone. The third-party components the host
does use are permissive, and each one is listed in
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) with its license text beside
it — the Qualcomm SGSR upscaler's BSD-3-Clause text is at
`nxnative/dm/android/shaders/sgsr1.LICENSE`, and the frame-generation pass's MIT
text at `nxnative/dm/android/gfx_vk_lsfg-LICENSE.txt`.

## What the app ships besides its own code

- **Third-party components and their licenses**: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md),
  the index of everything the app redistributes. The MIT components shipped as
  binaries carry their license text next to them, in
  `nxnative/dm/gfx/tools/dmsh_xlate_bin/NOTICE.md` and its `LICENSES/` folder.
- **Python modules** (lz4, capstone, pillow, fonttools, pyyaml, pycryptodome,
  backports.zstd) and **the .NET runtime**, fetched at build time into the
  app's payload.
- **No game content**: the app ships no game files, no keys, no firmware and
  nothing extracted from them. It ports the player's own game files, which the
  player supplies.

## Lossless Scaling's `Lossless.dll`

Players can import their own Lossless Scaling DLL for LSFG. The repository and the standard APK omit this proprietary file.

## Optional Vela stage

A developer can supply a local stage containing the Vela RIFE shaders and compiled graphs, the BananaNative Android bridge and the matching Qualcomm QNN runtime. See the [build instructions and source revisions](../docs/DEVELOPMENT_GUIDE.md#vela-rife-on-android).
