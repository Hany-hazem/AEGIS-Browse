# AEGIS browser (Windows build)

AEGIS is Firefox ESR 153 rebuilt under its own name: the window titles, About box, installer, icons and the executable (`aegis.exe`) all say AEGIS. The AEGIS extension is built in and locked. No Mozilla source is kept in this repo: the scripts here are applied to a Firefox source tarball. Options and reasons: [docs/windows_build.md](../docs/windows_build.md) (option B).

| File | What |
|---|---|
| `mozconfig` | Windows x64 target, cross-compiled on Linux with clang-cl; `--enable-bootstrap` fetches the toolchains and the Windows SDK |
| `make_branding.py` | creates `browser/branding/aegis` in the source tree from Mozilla's `unofficial` branding: names, installer strings, and every image redrawn with a **placeholder** shield. Also patches the source so AEGIS never starts in safe mode (see [Locking it down](#locking-it-down)) |
| `branding-art/` (optional) | real artwork from Task 3. Same file names as the branding folder; copied over the placeholders |
| `policies.json` | enterprise policies shipped in `distribution/`; see [Locking it down](#locking-it-down) |
| `build.sh` | branding → `mach build` → extension `.xpi` and policies into `dist/bin/distribution` → `mach package` |

## Build (Linux)

```bash
mkdir -p ~/projects/aegis-firefox && cd ~/projects/aegis-firefox
curl -LO https://archive.mozilla.org/pub/firefox/releases/153.8.0esr/source/firefox-153.8.0esr.source.tar.xz
tar xf firefox-153.8.0esr.source.tar.xz
python3 -m pip install --user Pillow   # make_branding.py draws the placeholder icons
rustup target add x86_64-pc-windows-msvc
# msiextract: `sudo apt install msitools`, or without sudo: `apt download msitools libmsi-1.0-0 libgcab-1.0-0`,
# `dpkg -x` them into ~/.local/msitools and put a wrapper on PATH that sets LD_LIBRARY_PATH
~/projects/AEGIS-Browse/browser/build.sh ~/projects/aegis-firefox/firefox-153.8.0
```

- **Needs:** about 40 GB of disk for the source, objdir and toolchains (`~/.mozbuild` alone is 11 GB), and about 30 GB of free RAM. On the AI PC, stop Strata first (`kill` the `serve.server` process on :8180), then restart it afterwards with `agent/scripts/run_models.sh 8180`.
- **Output:** `obj-aegis-win64/dist/aegis-153.8.0.en-US.win64.zip`. Unzip it on Windows and run `aegis.exe`.
- **Linux build (x86_64):** same steps with `MOZCONFIG=browser/mozconfig.linux` (objdir `obj-aegis-linux64`; no `msitools` or Windows Rust target needed). Then copy the `.xpi` and `policies.json` into `obj-aegis-linux64/dist/bin/distribution` as `build.sh` does, and `./mach package`. Output: `obj-aegis-linux64/dist/aegis-153.8.0.en-US.linux-x86_64.tar.xz` (101 MB, about 15 minutes with 10 jobs on 8 Dec). Run `./aegis/aegis`.

## Installers (9 Dec 2026)

- **Windows `setup.exe` (NSIS, Firefox's own installer):** after `build.sh`, run
  `make -C obj-aegis-win64/browser/installer/windows installer ZIP_IN=$PWD/obj-aegis-win64/dist/aegis-153.8.0.en-US.win64.zip`.
  This produces `obj-aegis-win64/dist/aegis-153.8.0.en-US.win64.installer.exe` (100 MB). The NSIS it uses comes from `~/.mozbuild/nsis`, which `mach` already installed, so there's nothing to add.
  - Tested in the Windows VM: `/S` installs silently in about 10 s into `C:\Program Files\AEGIS`, with the locked policies and built-in extension.
  - It creates Start-menu and desktop shortcuts, and the Add/Remove Programs entry shows publisher "AEGIS-Browse".
  - `make_branding.py` sets that publisher and drops the Private Browsing shortcut.
- **Linux `.deb`:** `browser/make_deb.sh <linux tar.xz> <version> [out.deb]` needs only `dpkg-deb`.
  - It installs to `/opt/aegis` (root-owned, so a child account can't edit the policies) and adds `/usr/bin/aegis`, a menu entry and icons.
  - Tested on a clean Ubuntu 24.04 container: `apt install ./AEGIS-beta-linux-amd64.deb` pulls in the dependencies, the browser runs, and `apt remove` cleans up.

## Status (7 Dec 2026)

- **Built:** first full build plus packaging took about 25 minutes on the Ryzen 9 9900X (20 jobs), after a 20-minute configure that downloads about 11 GB of toolchains once.
- **Package:** `aegis-153.8.0.en-US.win64.zip`, 132 MB (the last check used a zip repacked with the final `policies.json` and extension; `build.sh` produces the same). It contains `aegis.exe`, the Visual C++ runtime DLLs, `application.ini` with `Name=AEGIS`, and `distribution/` with the extension and policies.
- **Tested on Windows Server 2022** (a VM, no internet). The first package would not start: `VCRUNTIME140_1.dll` and `MSVCP140.dll` were missing, because local builds only ship the Visual C++ runtime with `--with-redist`. That option is now in `mozconfig`. The rebuilt zip (132 MB, rebuild about 8 minutes) runs on a clean VM with nothing else installed:
  - the window title ends in "— AEGIS"; the About box, new tab page, add-ons page and prompts all say AEGIS;
  - the file properties show ProductName and FileDescription AEGIS;
  - on first run the extension opens its "Pair AEGIS with your parent" page;
  - about:addons lists AEGIS as enabled with no on/off switch (locked), and about:policies shows every policy from `policies.json` active.
  Screenshots: [`screenshots/`](screenshots/).
- **Online test on Windows** (same VM with internet, against the Render server, after the lock-down changes): the child's pairing code was confirmed by the demo parent, and Render returned a device. Safe pages opened (`bio_en`, `football_news`, and `bio_en` again from cache). `alcohol_en`, `scam_en` (twice), `inject_en` and `selfharm_post` went to AEGIS screens in 1–5 s, and `1xbet.com` hit the list block. `view-source:` and `about:reader` copies of harmful pages went to AEGIS screens too, and `file:///` showed "Blocked Page". An unsigned third-party `.xpi` was refused, and about:support is blocked. A PDF sent as a download opened inline in the PDF viewer. `aegis.exe -safe-mode` and `MOZ_SAFE_MODE_RESTART=1` both started normally, with the extension running and still blocking. The parent got 2 alerts (self-harm and scam), with evidence released from the vault. Screenshot of the help screen: [`screenshots/help-screen.png`](screenshots/help-screen.png).
- The profile folder is `%APPDATA%\Mozilla\AEGIS` (the vendor stays Mozilla), and the file properties still say "Mozilla Corporation".
- about:addons shows "AEGIS could not be verified for use in AEGIS" under the extension, because it is unsigned. It still runs.
- The About box keeps Mozilla's "global community… make a donation" lines.

## Locking it down

A child using the browser must not be able to turn the AEGIS extension off or get around it. Checked against the Firefox 153 source and on Windows.

| Way around it | What stops it |
|---|---|
| Disable or remove the extension in about:addons | `Extensions.Locked` |
| Install another extension (a VPN or proxy add-on, an unsigned `.xpi`) | `ExtensionSettings`: every add-on blocked except ours; `InstallAddonsPermission` off |
| Someone publishes an add-on with our ID on addons.mozilla.org, and it arrives as an "update" | `updates_disabled` for our ID and `extensions.update.enabled` locked off; a new version ships with a rebuild |
| Hold Shift at launch, or add `-safe-mode` to the shortcut (safe mode runs no extensions) | Source patch in `toolkit/xre/SafeMode.h`. On Windows this check runs before `policies.json` is read and only honours a registry policy, so the policy alone does not stop it |
| Kill the browser 4 times during startup until it offers safe mode itself, or set `MOZ_SAFE_MODE_RESTART=1` in a shortcut | Same patch (the restart branch), plus `toolkit.startup.max_resumed_crashes = -1` so it never asks |
| Troubleshoot Mode from the Help menu or about:support; Refresh AEGIS | `DisableSafeMode`, `DisableProfileRefresh`, `BlockAboutSupport` |
| Private windows (extensions don't run there by default) | `DisablePrivateBrowsing` |
| about:config, developer tools | `BlockAboutConfig`, `DisableDeveloperTools` |
| `view-source:` or Reader view (`about:reader`) shows a page without the content script | the extension reloads the real page; Reader view isn't offered (`reader.parse-on-load.enabled` off) |
| Save a page, then open the `file://` copy | `WebsiteFilter` blocks `file:///*`. Side effects: local HTML files, and files opened from the downloads panel, show "Blocked Page". PDFs that sites send as downloads open inline from the web instead (`browser.download.open_pdf_attachments_inline` locked on) |
| Firefox's built-in VPN (IP Protection), turned on by a remote rollout | `IPProtectionAvailable` off, `DisableRemoteImprovements`, `DisableFirefoxAccounts` |
| Link Preview and the AI features read pages outside the check | `browser.ml.linkPreview.enabled` locked off, `GenerativeAI` off |
| DNS-over-HTTPS (gets around the lists) | `DNSOverHTTPS` off and locked |
| Turn tracking protection down to Standard or off in Settings | `EnableTrackingProtection`: Strict, locked (ADR-34). If Strict breaks Google sign-in, Classroom or YouTube embeds, drop `Category` and keep it locked with cryptomining and fingerprinting blocking on |
| A site turns on the camera, microphone, location or notifications | `Permissions`: `BlockNewRequests` + `Locked` for all four (ADR-34). Camera and mic stay allowed for school video calls: `meet.google.com`, `zoom.us`, `app.zoom.us`, `classroom.google.com`, `teams.microsoft.com` (exact origins, no subdomains) |

Blocking every other add-on also blocks language packs and dictionaries. This build is English-only, and English spell-check is built in. To add Arabic, ship its language pack and dictionary in `distribution/extensions/` and give each ID its own `allowed` entry in `ExtensionSettings`.

Out of scope: a child with admin rights, file access to the install or profile folder, or another browser. Use Windows parental controls (Family Safety) for those.

## Why the extension loads unsigned

Mozilla enforces add-on signing only on release and beta builds that are not ESR (`toolkit/moz.configure`, `require_signing`). This is an ESR tree, so the extension in `distribution/extensions/` installs into each new profile, and `policies.json` locks it.

## Limits

- The icons are placeholders until Task 3 supplies artwork.
- The build is not code-signed, so Windows SmartScreen warns on first run.
- No auto-update: a new version means a rebuild.
- Lock other browsers with Windows parental controls (Family Safety), or the teen can simply use another one.
