# AEGIS browser (Windows build)

AEGIS is Firefox ESR 153 rebuilt under its own name: the window titles, About box, installer, icons and the executable (`aegis.exe`) all say AEGIS. The AEGIS extension is built in and locked. No Mozilla source is kept in this repo: the scripts here are applied to a Firefox source tarball. Options and reasons: [docs/windows_build.md](../docs/windows_build.md) (option B).

| File | What |
|---|---|
| `mozconfig` | Windows x64 target, cross-compiled on Linux with clang-cl; `--enable-bootstrap` fetches the toolchains and the Windows SDK |
| `make_branding.py` | creates `browser/branding/aegis` in the source tree from Mozilla's `unofficial` branding: names, installer strings, and every image redrawn with a **placeholder** shield |
| `branding-art/` (optional) | real artwork from Task 3. Same file names as the branding folder; copied over the placeholders |
| `policies.json` | enterprise policies shipped in `distribution/`: extension locked (can't be disabled or removed), no about:config, no private windows, no developer tools, no DNS-over-HTTPS (keeps the lists working), no telemetry or updates |
| `build.sh` | branding → `mach build` → extension `.xpi` and policies into `dist/bin/distribution` → `mach package` |

## Build (Linux)

```bash
mkdir -p ~/projects/aegis-firefox && cd ~/projects/aegis-firefox
curl -LO https://archive.mozilla.org/pub/firefox/releases/153.8.0esr/source/firefox-153.8.0esr.source.tar.xz
tar xf firefox-153.8.0esr.source.tar.xz
rustup target add x86_64-pc-windows-msvc
# msiextract: `sudo apt install msitools`, or without sudo: `apt download msitools libmsi-1.0-0 libgcab-1.0-0`,
# `dpkg -x` them into ~/.local/msitools and put a wrapper on PATH that sets LD_LIBRARY_PATH
~/projects/AEGIS-Browse/browser/build.sh ~/projects/aegis-firefox/firefox-153.8.0
```

- **Needs:** about 40 GB of disk for the source, objdir and toolchains (`~/.mozbuild` alone is 11 GB), and about 30 GB of free RAM. On the AI PC, stop Strata first (`kill` the `serve.server` process on :8180), then restart it afterwards with `agent/scripts/run_models.sh 8180`.
- **Output:** `obj-aegis-win64/dist/aegis-153.8.0.en-US.win64.zip`. Unzip it on Windows and run `aegis.exe`.

## Status (7 Dec 2026)

- **Built:** first full build plus packaging took about 25 minutes on the Ryzen 9 9900X (20 jobs), after a 20-minute configure that downloads about 11 GB of toolchains once.
- **Package:** `aegis-153.8.0.en-US.win64.zip`, 132 MB. It contains `aegis.exe`, the Visual C++ runtime DLLs, `application.ini` with `Name=AEGIS`, and `distribution/` with the extension and policies.
- **Tested on Windows Server 2022** (a VM, no internet). The first package would not start: `VCRUNTIME140_1.dll` and `MSVCP140.dll` were missing, because local builds only ship the Visual C++ runtime with `--with-redist`. That option is now in `mozconfig`. The rebuilt zip (132 MB, rebuild about 8 minutes) runs on a clean VM with nothing else installed:
  - the window title ends in "— AEGIS"; the About box, new tab page, add-ons page and prompts all say AEGIS;
  - the file properties show ProductName and FileDescription AEGIS;
  - on first run the extension opens its "Pair AEGIS with your parent" page;
  - about:addons lists AEGIS as enabled with no on/off switch (locked), and about:policies shows every policy from `policies.json` active.
  Screenshots: [`screenshots/`](screenshots/).
- The profile folder is `%APPDATA%\Mozilla\AEGIS` (the vendor stays Mozilla), and the file properties still say "Mozilla Corporation".
- about:addons shows "AEGIS could not be verified for use in AEGIS" under the extension, because it is unsigned. It still runs.
- The About box keeps Mozilla's "global community… make a donation" lines.

## Why the extension loads unsigned

Mozilla enforces add-on signing only on release and beta builds that are not ESR (`toolkit/moz.configure`, `require_signing`). This is an ESR tree, so the extension in `distribution/extensions/` installs into each new profile, and `policies.json` locks it.

## Limits

- The icons are placeholders until Task 3 supplies artwork.
- The build is not code-signed, so Windows SmartScreen warns on first run.
- No auto-update: a new version means a rebuild.
- Lock other browsers with Windows parental controls (Family Safety), or the teen can simply use another one.
