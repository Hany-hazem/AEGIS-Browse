# Building the AEGIS browser for Windows: options (research note, 7 Dec 2026)

> For Hany (owner of `browser/`). Nothing here has been built or downloaded yet. These are options to choose from.

## What this PC has

- Ryzen 9 9900X (24 threads), 59 GB RAM, KVM and `qemu-system-x86_64` installed.
- Disk: `/` has 121 GB free; `/run/media/hani/data` has 38 GB free (96% full).
- Windows media: `/run/media/hani/data/elsayes-winvm/server2022.iso`. It is Windows Server 2022, sitting next to an existing VM disk (`win.qcow2`, 11 GB) from another project. Nothing in that folder was touched.
- Memory is tight while the AI PC runs: Strata locks about 36 GB of RAM. A Firefox build, or a Windows VM with 16 GB, needs the models stopped first.

## Option A: repack the official Firefox (no compiling), recommended for the deadline

1. Take the official **Firefox ESR** Windows installer and unpack it on Linux with `7z`.
2. Add a `distribution/` folder holding:
   - `policies.json` (enterprise policies): force-install the AEGIS extension, block `about:config`, about:addons changes and private browsing, lock the homepage, turn off DNS-over-HTTPS so the lists keep working;
   - `distribution.ini`: partner name, about-box text, default prefs.
3. Repack it as a zip, or wrap it in a small NSIS or Inno Setup installer.

- **Extension signing:** Firefox release only loads signed extensions. ESR can turn the check off by policy since Firefox 112 ([bug 1819744](https://bugzilla.mozilla.org/show_bug.cgi?id=1819744)), but Mozilla's support page now says most recent ESRs enforce signing ([support article](https://support.mozilla.org/kb/add-on-signing-in-firefox)). The safe path is **unlisted signing on AMO** with `web-ext sign`. It is free and automated, gives a signed `.xpi` that works in every Firefox, and needs a Mozilla account with an API key. Creating that account is Hany's step.
- **Branding:** the name and logo stay "Firefox". Only a real build can change them.
- **Effort:** about an hour, all on Linux. Test it in a Windows VM.

## Option B: cross-compile a branded build on this Linux PC

Mozilla supports building Firefox for Windows on Linux with clang-cl (Tier 1). The mozconfig uses `--target=x86_64-pc-windows-msvc` and `--enable-bootstrap`. Bootstrap downloads the Visual Studio and Windows SDK sysroot from Mozilla's toolchain index, so no Windows machine is needed ([Working with ESR115](https://firefox-source-docs.mozilla.org/contributing/build/working_with_esr_115.html), [supported hosts and targets](https://firefox-source-docs.mozilla.org/contributing/build/supported.html), [background](https://glandium.org/blog/?p=4020)).

- **Changes:** branding goes in `browser/branding/aegis/` (name, icons), selected with `--with-branding=browser/branding/aegis`. Prefs go in a `firefox-branding.js`. The extension ships as a system add-on under `browser/extensions/`, which needs no AMO signature because it is built in.
- **Needs:**
  - about 40 GB on `/` (source plus objdir);
  - `msitools` and the Rust target `x86_64-pc-windows-msvc`;
  - about 1 to 2 hours for the first build on 24 threads, with the models stopped for RAM.
- **Risk:** the first build of a Firefox tree always hits something. Keep option A as the fallback for the video.
- An *artifact* build (downloading prebuilt binaries and rebuilding only the front end) only targets the host platform, so it can't make a Windows build from Linux.

## Option C: build inside a Windows VM

This means installing Windows Server 2022 from the ISO above (an evaluation licence), then Visual Studio Build Tools, MozillaBuild and the Firefox source. It is slower than option B for the same result, and the data disk doesn't have room for it. Only worth it if B fails for a Windows-only reason. Either way, a VM is useful for **testing** the installer, A or B.

## Suggested order

1. Option A now, so the demo has a Windows browser with the extension forced on.
2. Option B after code freeze if there is time, for real AEGIS branding.
