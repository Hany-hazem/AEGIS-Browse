"""Create browser/branding/aegis in a Firefox source tree from Mozilla's "unofficial" branding.

    python3 browser/make_branding.py <firefox-src>

Names come from the branding files below; every PNG/ICO/BMP/SVG is redrawn at its original size with a
placeholder AEGIS shield, so the build finds every file it expects. Task 3 can drop real artwork into
browser/branding-art/ (same file names) and it is copied over the placeholders.
"""
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

NAME = "AEGIS"
VENDOR = "AEGIS-Browse"
BG, FG = (15, 23, 32, 255), (56, 189, 248, 255)  # dark navy, sky blue

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{w}" height="{h}">
<path d="M32 4 L56 13 V30 C56 45 46 55 32 60 C18 55 8 45 8 30 V13 Z" fill="#0f1720" stroke="#38bdf8" stroke-width="4"/>
<text x="32" y="41" font-family="sans-serif" font-size="24" font-weight="700" text-anchor="middle" fill="#38bdf8">A</text>
</svg>
"""
WORDMARK = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 172 42" width="172" height="42">
<text x="0" y="34" font-family="sans-serif" font-size="36" font-weight="700" fill="context-fill #20123a">AEGIS</text>
</svg>
"""


def shield(size: tuple[int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    s = min(w, h)
    ox, oy = (w - s) / 2, (h - s) / 2
    pts = [(32, 4), (56, 13), (56, 30), (50, 46), (32, 60), (14, 46), (8, 30), (8, 13)]
    d = ImageDraw.Draw(img)
    d.polygon([(ox + x * s / 64, oy + y * s / 64) for x, y in pts], fill=BG, outline=FG, width=max(1, s // 16))
    if s >= 20:
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", int(s * 0.4))
        except OSError:
            font = ImageFont.load_default()
        d.text((w / 2, oy + s * 0.52), "A", fill=FG, font=font, anchor="mm")
    return img


def banner(size: tuple[int, int]) -> Image.Image:
    """Wide images (installer header/side bitmaps): navy background, shield on the left."""
    w, h = size
    img = Image.new("RGBA", size, BG)
    s = min(h, w)
    img.alpha_composite(shield((s, s)), (0, 0) if w > h else (0, (h - s) // 4))
    return img


def redraw(path: Path) -> None:
    ext = path.suffix.lower()
    if ext == ".svg":
        text = path.read_text(errors="ignore")
        if "wordmark" in path.name:
            path.write_text(WORDMARK)
        else:
            w = re.search(r'width="([\d.]+)', text)
            h = re.search(r'height="([\d.]+)', text)
            path.write_text(SVG.format(w=w.group(1) if w else 64, h=h.group(1) if h else 64))
        return
    with Image.open(path) as old:
        if ext == ".ico":
            sizes = sorted(old.info.get("sizes") or {old.size}, reverse=True)
            sizes = [s for s in sizes if s[0] <= 256] or [(256, 256)]
            shield(sizes[0]).save(path, format="ICO", sizes=sizes)
            return
        size = old.size
    img = banner(size) if max(size) > 1.6 * min(size) else shield(size)
    if ext == ".bmp":
        img.convert("RGB").save(path, format="BMP")
    else:
        img.save(path)


def main(src: Path) -> None:
    base = src / "browser" / "branding"
    out = base / "aegis"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base / "unofficial", out)

    for f in out.rglob("*"):
        if f.is_file() and f.suffix.lower() in {".png", ".ico", ".bmp", ".svg"}:
            redraw(f)

    # names: configure.sh (MOZ_APP_DISPLAYNAME), brand.properties/brand.ftl (user-facing strings), branding prefs
    for f in out.rglob("*"):
        if f.is_file() and f.suffix in {".sh", ".properties", ".ftl", ".js", ".nsi", ".nsh", ".dtd", ".mozbuild", ".build"}:
            t = f.read_text(errors="ignore")
            n = (t.replace("Firefox Nightly", NAME).replace("Nightly", NAME)
                  .replace("Mozilla Developer Preview", NAME).replace("Mozilla Firefox", NAME))
            n = re.sub(r"(MOZ_APP_DISPLAYNAME=).*", rf"\1{NAME}", n)
            n = re.sub(r"(MOZ_MACBUNDLE_ID=).*", r"\1aegisbrowser", n)
            n = re.sub(r"(-brand-product-name = ).*", rf"\1{NAME}", n)
            n = re.sub(r"(-vendor-short-name = ).*", rf"\1{VENDOR}", n)
            n = re.sub(r'(!define CompanyName\s+)".*"', rf'\1"{VENDOR}"', n)
            n = re.sub(r'(!define URLInfoAbout\s+)".*"', r'\1"https://github.com/Hany-hazem/AEGIS-Browse"', n)
            if n != t:
                f.write_text(n)

    art = Path(__file__).parent / "branding-art"
    if art.is_dir():
        shutil.copytree(art, out, dirs_exist_ok=True)

    # About box: drop Mozilla's community/donation lines and the Firefox trademark line
    with (out / "content" / "aboutDialog.css").open("a") as css:
        css.write("\n/* AEGIS */\n#communityExperimentalDesc, #communityDesc, #contributeDesc, #trademark { display: none !important; }\n")
    # Night Shield window shape: pill tabs and a rounded address bar (colours come from the extension's theme)
    shared = src / "browser" / "themes" / "shared" / "browser-shared.css"
    marker = "/* AEGIS Night Shield shape */"
    t = shared.read_text()
    if marker not in t:
        shared.write_text(t + f"""
{marker}
:root {{
  --tab-border-radius: 999px !important;
  --tab-block-margin: 5px !important;
  --urlbar-border-radius: 17px !important;
  --toolbarbutton-border-radius: 10px !important;
}}
""")
    # User-Agent says "Firefox/153.0", not "AEGIS/153.8.0": sites with bot filters (ekb.eg) reset unknown browsers.
    # Only the project's moz.configure may set this (mozconfig is refused).
    mc = src / "browser" / "moz.configure"
    marker = "# AEGIS: standard User-Agent"
    t = mc.read_text()
    if marker not in t:
        mc.write_text(t + f'\n{marker}\nimply_option("MOZ_APP_UA_NAME", "Firefox")\n')
    # No fox: Firefox's mascot illustrations (Settings promos, AI controls, error pages) and the "About" icon become
    # the AEGIS shield. Overwritten on every run, so a source refresh can't bring the fox back.
    shield = ('<path d="M32 4L54 12V30C54 44 44.5 54.5 32 60C19.5 54.5 10 44 10 30V12L32 4Z" fill="#0B2F39"/>'
              '<path d="M32 4L54 12V30C54 44 44.5 54.5 32 60V4Z" fill="#0F4C5C"/>'
              '<path d="M32 5.6L52.5 13V30C52.5 43.2 43.6 53 32 58.3C20.4 53 11.5 43.2 11.5 30V13L32 5.6Z" '
              'stroke="#2DD4BF" stroke-opacity="0.85" stroke-width="2.2" stroke-linejoin="round" fill="none"/>'
              '<path d="M21 45L32 17L43 45" stroke="#F6F4EE" stroke-width="5.5" stroke-linecap="round" '
              'stroke-linejoin="round" fill="none"/><path d="M25.6 35H38.4" stroke="#2DD4BF" stroke-width="4.5" '
              'stroke-linecap="round"/>')
    art = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140"><circle cx="70" cy="70" r="66" '
           'fill="#2DD4BF" fill-opacity="0.14"/><g transform="translate(30 28) scale(1.25)">' + shield + '</g>{badge}</svg>\n')
    warn = ('<circle cx="104" cy="104" r="17" fill="#D97706" stroke="#FFFFFF" stroke-width="3"/>'
            '<path d="M104 94V106" stroke="#FFFFFF" stroke-width="4.5" stroke-linecap="round"/>'
            '<circle cx="104" cy="113.5" r="2.6" fill="#FFFFFF"/>')
    files = {"toolkit/themes/shared/illustrations/kit-happy.svg": "", "toolkit/themes/shared/illustrations/kit-in-circle.svg": "",
             "toolkit/themes/shared/illustrations/error-malformed-url.svg": "", "browser/themes/shared/preferences/fox-ai.svg": "",
             "browser/themes/shared/sidebar/foxy.svg": "", "browser/themes/shared/privatebrowsing/fox-tail.svg": "",
             "toolkit/themes/shared/illustrations/kit-concerned.svg": warn,
             "toolkit/themes/shared/illustrations/security-error.svg": warn,
             "toolkit/themes/shared/illustrations/no-connection.svg": warn}
    for rel, badge in files.items():
        (src / rel).write_text(art.format(badge=badge))
    (src / "browser/themes/shared/sidebar/firefox.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none" stroke="context-fill" '
        'stroke-linecap="round" stroke-linejoin="round"><path d="M32 5L53 12.5V30C53 43.5 44 53.5 32 59C20 53.5 11 43.5 '
        '11 30V12.5L32 5Z" stroke-width="5"/><path d="M22.5 43L32 19L41.5 43M26.5 34H37.5" stroke-width="5.5"/></svg>\n')

    # Help -> AEGIS: support and feedback links go to the project's GitHub issues instead of Mozilla's sites
    # (app.* prefs can't be set by policy). The topic Firefox appends becomes an issue search.
    fx = src / "browser/app/profile/firefox.js"
    t = fx.read_text()
    gh = "https://github.com/Hany-hazem/AEGIS-Browse/issues"
    t2 = re.sub(r'pref\("app\.support\.baseURL", "[^"]*"\);', f'pref("app.support.baseURL", "{gh}?q=");', t)
    t2 = re.sub(r'pref\("app\.feedback\.baseURL", "[^"]*"\);', f'pref("app.feedback.baseURL", "{gh}/new");', t2)
    if t2 != t:
        fx.write_text(t2)

    # About > Updates: there is no Firefox updater; the AEGIS extension checks the AEGIS server and the new tab shows
    # a download link when a newer beta is out
    ftl = src / "browser/locales/en-US/browser/preferences/preferences.ftl"
    t = ftl.read_text()
    t2 = t.replace("    .message = Updates are managed by your operating system",
                   "    .message = AEGIS is in beta. It checks for new versions itself, and your new tab page shows a download link when one is out.")
    if t2 != t:
        ftl.write_text(t2)

    # Windows installer: Add/Remove Programs shows our publisher, and no "Private Browsing" shortcut (private
    # windows are off by policy for a child's browser)
    for rel, a, b in (("browser/installer/windows/nsis/shared.nsh",
                       '"Publisher" "Mozilla" 0', '"Publisher" "${CompanyName}" 0'),
                      ("browser/installer/windows/nsis/installer.nsi",
                       'StrCpy $AddPrivateBrowsingSC "1"', 'StrCpy $AddPrivateBrowsingSC "0"')):
        f = src / rel
        t = f.read_text()
        if a in t:
            f.write_text(t.replace(a, b))

    # What My Parent Sees opens at 330px (Firefox's 18em squeezed the ledger); a width the user drags to still wins,
    # since Firefox keeps it as an inline style
    marker = "/* AEGIS sidebar width */"
    t = shared.read_text()
    if marker not in t:
        shared.write_text(t + f"""
{marker}
:root #sidebar-box {{
  width: 330px;
}}
""")

    # the built-in extension ships in distribution/extensions (see build.sh); signing is not enforced on ESR,
    # and this pref makes that explicit (policies.json blocks every other extension)
    prefs = out / "pref" / "firefox-branding.js"
    prefs.parent.mkdir(exist_ok=True)
    with prefs.open("a") as p:
        p.write('\n// AEGIS\npref("xpinstall.signatures.required", false);\npref("browser.startup.homepage_override.mstone", "ignore");\n'
                # no automatic safe mode after repeated startup crashes (a child could force it with Task Manager)
                'pref("toolkit.startup.max_resumed_crashes", -1);\n'
                # Reader view shows pages without our content script: don't offer it
                'pref("reader.parse-on-load.enabled", false);\n')
    # the packager ships distribution/ (our extension + policies.json) only in Mozilla's own builds; ship it in ours
    manifest = src / "browser" / "installer" / "package-manifest.in"
    m = manifest.read_text()
    guarded = "#if defined(BUILT_BY_MOZILLA)\n@RESPATH@/distribution/*\n#endif"
    if guarded in m:
        manifest.write_text(m.replace(guarded, "@RESPATH@/distribution/*"))
    elif "@RESPATH@/distribution/*" not in m:
        sys.exit("package-manifest.in: distribution/ line not found; check the Firefox version")
    # Safe mode starts without extensions. Shift at launch / -safe-mode is checked before policies.json is read
    # (it only honours a registry policy), and the restart path (MOZ_SAFE_MODE_RESTART: crash recovery, Help
    # menu, or set by hand in a shortcut) ignores policy entirely. AEGIS never enters safe mode.
    safe = src / "toolkit" / "xre" / "SafeMode.h"
    s = safe.read_text()
    for old, new in [('if (result && PolicyCheckBoolean(L"DisableSafeMode")) {', "if (result) {  // AEGIS: never start in safe mode"),
                     ('if (EnvHasValue("MOZ_SAFE_MODE_RESTART")) {\n    result = true;',
                      'if (EnvHasValue("MOZ_SAFE_MODE_RESTART")) {\n    result = false;  // AEGIS: never start in safe mode')]:
        if old in s:
            s = s.replace(old, new)
        elif new not in s:
            sys.exit(f"SafeMode.h: {old.splitlines()[0]!r} not found; check the Firefox version")
    safe.write_text(s)
    # Distribution add-on upgrades: Firefox only re-checks distribution/extensions when the ESR app version changes,
    # so beta releases (0.3.x on 153.8.0) would keep the old cached extension. Always let installDistributionAddon
    # compare our extension's version against the profile copy (it is a no-op when equal or older).
    xpi_prov = src / "toolkit" / "mozapps" / "extensions" / "internal" / "XPIProvider.sys.mjs"
    xp = xpi_prov.read_text()
    old_guard = ("        if (\n"
                 "          !aAppChanged &&\n"
                 "          Services.prefs.prefHasUserValue(PREF_BRANCH_INSTALLED_ADDON + id)\n"
                 "        ) {")
    new_guard = ("        if (\n"
                 "          !aAppChanged &&\n"
                 '          id !== "aegis@aegis-browse.example" &&\n'
                 "          Services.prefs.prefHasUserValue(PREF_BRANCH_INSTALLED_ADDON + id)\n"
                 "        ) {")
    if old_guard in xp:
        xpi_prov.write_text(xp.replace(old_guard, new_guard))
    elif new_guard not in xp:
        sys.exit("XPIProvider.sys.mjs: installDistributionAddons guard not found; check the Firefox version")
    print(f"branding written to {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 browser/make_branding.py <firefox-src>")
    main(Path(sys.argv[1]))
