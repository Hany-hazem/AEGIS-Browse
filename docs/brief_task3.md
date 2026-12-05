# Task 3 brief: the browser front end

> **Who this is for:** the Task 3 teammate. Your work is HTML, CSS and a bit of JavaScript: the screens the teen actually sees. Read [team.md](team.md) first, then this page.
>
> Markers: **`[DECIDED]`** agreed, ask before changing · **`[ASSUMPTION]`** a proposal, change it if you have a reason · **`[OPEN]`** yours to decide.

## 1. What you build, in one paragraph

Everything the teen **sees** in AEGIS: the browser's look (colours, icons, theme), the **new-tab page** with bookmarks and study shortcuts, the **"Checking this page..."** cover, the **blocked** page with a safe alternative, the **help** screen for serious cases, the **"can't check right now"** page, the **pairing** screen, and the **"What My Parent Sees" ledger** in the sidebar. All of it in **English and Egyptian Arabic**. It should feel calm and fair, never scary or blaming: this is the product's personality.

## 2. Where you fit

```mermaid
flowchart LR
  subgraph Browser["AEGIS browser (Firefox build)"]
    direction TB
    FF["Firefox itself<br/>tabs · bookmarks · menus<br/>(Hany builds, you style)"]
    subgraph EXT["Built-in extension"]
      UI["ui/ (T3, you)<br/>new tab · cover · blocked · help<br/>can't-check · pairing · sidebar ledger"]
      BG["background (T4)<br/>talks to the server"]
      UI <-- "runtime messages" --> BG
    end
  end
  BG -- HTTPS --> API["Agent API (Task 1)"]
```

**Tabs and bookmarks `[ASSUMPTION]`:** Firefox already has excellent tabs and bookmarks, and rebuilding them is weeks of work. The proposal: **don't rebuild them, restyle them** (theme + branding) and add a custom new-tab page that shows bookmarks and study links. Discuss with Hany on day 1 if you see it differently.

**Boundary with Task 4 `[ASSUMPTION]`:** you both work in `extension/`. You own `extension/ui/`. Your pages **never call the server directly**: they send a message to Task 4's background, which holds the device key ([brief_task4.md § 5](brief_task4.md#5-messages-between-the-ui-t3-and-the-background-t4)).

## 3. The screens

```mermaid
flowchart TD
  FIRST([First launch]) --> NOTICE["Teen notice<br/>what AEGIS does and doesn't collect"] --> PAIR["Pairing screen<br/>big 6-digit code for the parent"]
  PAIR --> NT["New-tab page<br/>bookmarks · study shortcuts"]
  NT --> PAGE([Teen opens a page])
  PAGE --> COVER["Checking this page...<br/>(1–3 s)"]
  COVER -- allow --> WEB[the page]
  COVER -- "block (values, adult, scam…)" --> BLK["Blocked page<br/>short reason + safe alternative link"]
  COVER -- "serious (self-harm, break-glass)" --> HELP["Help screen<br/>care message + 16328 / 16000"]
  COVER -- "server down" --> CANT["We can't check this page right now"]
  COVER -- "too many checks" --> RL["Slow down a little"]
  WEB -.-> BLUR["blurred image with<br/>'this was hidden' note"]
  SIDE["Sidebar: What My Parent Sees<br/>ledger + add a note"]
```

| Screen | Shown when | Content comes from |
|---|---|---|
| **Teen notice** | first launch | your text: labels and counts only, no URLs; evidence only in an emergency, and you'll see it in the ledger |
| **Pairing** | not paired yet | message `pair.start` → show `code`; poll `pair.status` until `active` |
| **New tab** | every new tab | `browser.bookmarks` API + a fixed list of study links (EKB, Classroom, school platforms) |
| **Checking cover** | unknown page is being checked | static design; Task 4 injects it into the page, so send them plain HTML + CSS that doesn't depend on the page's styles |
| **Blocked** | `verdict: block` | URL params `reason` + `links`; texts from `help_texts.yaml`, links from `safe_links.yaml` |
| **Help** | `help_screen.show` | `text_key` + hotlines (16328 mental health, 16000 child helpline), **help first, before any explanation** |
| **Can't check** | server unreachable / timeout | text `checker_unavailable`; reassure that known sites like Classroom still work |
| **Rate-limited** | 429 from the server | a calm "slow down" message, different from can't-check |
| **Image blur** | NSFWJS flagged an image | CSS blur + small "this was hidden" note; Task 4 applies it, you design it |
| **Ledger sidebar** | teen opens the sidebar | message `ledger.get`; each entry: kind, time, `reason`, the exact `payload` text, status `pending_send` / `sent`, teen notes; a box to add a note (`ledger.note`, max 280 chars). **No delete button** `[DECIDED]` |

## 4. Texts and languages

- **All teen-facing texts are hand-written, never AI-written** `[DECIDED]`. They live in [`agent/aegis/config/help_texts.yaml`](../agent/aegis/config/help_texts.yaml) (care messages, can't-check) and [`safe_links.yaml`](../agent/aegis/config/safe_links.yaml) (alternative links per category). The server only sends a **key** like `scam_care`; your page looks it up. Copy these files into the extension as JSON at build time so they're the same everywhere.
- UI labels (buttons, headings) go in `extension/_locales/en/messages.json` and `extension/_locales/ar/messages.json` (Firefox's built-in `browser.i18n`).
- Language = the parent's choice from device config (`config.get`).
- **Arabic is right-to-left:** set `dir="rtl"` on `<html>`, use CSS logical properties (`margin-inline-start` instead of `margin-left`), and test every screen in both directions.
- Tone: short sentences, kind, never "you did something wrong". Show the help numbers big and tappable (`tel:16328`).

## 5. The ledger sidebar in detail

This is the **"fair to teens"** moment of the demo (scenario 8): the teen and the parent see **the same text, word for word**.

```mermaid
sequenceDiagram
  participant S as Sidebar (you)
  participant B as Background (T4)
  participant A as Agent API
  S->>B: {type: "ledger.get"}
  B->>A: GET /v1/ledger
  A-->>B: entries[]
  B-->>S: entries[]
  S->>S: render each entry as TEXT<br/>(pending_send shows "will be sent at …")
  S->>B: {type: "ledger.note", entry_id, text}
  B->>A: POST /v1/ledger/{entry_id}/note
  A-->>B: ok
  B-->>S: ok → re-render
```

Entry kinds to design for: `digest` (weekly summary with traffic lights), `alert` (break-glass), `breakglass_release` (evidence was shared, and why), `manual_unlock` (parent opened the vault), `settings_change` (parent changed a rule). Example payloads: [brief_task1.md § B4.2–B4.3](brief_task1.md#b42-get-v1digestdevice_idperioddayweekmonthyear).

Declare the sidebar in `manifest.json` with `sidebar_action` (Firefox only, which is exactly us).

## 6. Browser look `[ASSUMPTION]`

- **Theme:** a Firefox static theme (colours for the toolbar, tabs, frame) in the extension's `manifest.json` `theme` key, using the team's colours when the design guidelines arrive.
- **Branding:** name "AEGIS", logo, icons. Hany puts them into the Firefox build (`browser/branding/`); you design them (SVG + PNG at 16, 32, 48, 128, 256 px). **No Firefox name or logo anywhere** `[DECIDED]`.
- **Fonts:** bundle font files inside the extension (no Google Fonts links). Pick one that has good Arabic, e.g. Noto Sans Arabic / IBM Plex Sans Arabic / Cairo.

## 7. Day 1: get something on screen

1. **Install:** Git, Node.js LTS, Firefox, VS Code. Clone the repo, branch `git switch -c task3/ui`.
2. **Design first, in plain files:** make `extension/ui/blocked.html`, `help.html`, `cant-check.html` as normal HTML pages and open them directly in Firefox. Use fake values in the URL (`blocked.html?reason=scam_pattern&links=scam`). No server needed.
3. **Arabic:** add the RTL version of each page and check it looks right.
4. **Sidebar with fake data:** build `ui/sidebar.html` from [`contracts/examples/ledger.json`](../contracts/examples/ledger.json) (a real server response). Load the extension with `web-ext run` (or `about:debugging` → "Load Temporary Add-on") to see it in the sidebar.
5. **Then wire messages:** replace the fake JSON with `browser.runtime.sendMessage({type: "ledger.get"})` once Task 4's background answers it. Until then, a tiny fake background that returns the example JSON lets you keep going.
6. Commit, push, open a draft PR.

## 8. Rules you must not break

- **Render everything as text.** Use `textContent`, never `innerHTML` with server or page data. The ledger can contain text from web pages.
- **Never show the blocked site's address** on the blocked page or put it in a URL parameter. Use the reason and links keys only.
- **No external resources:** no CDN scripts, no web fonts, no images from other sites. Everything is bundled. (It's a privacy browser, and pages must work when offline.)
- The help screen always shows help **first**.
- Accessible: real buttons, visible focus, good contrast, `lang` set on every page, text readable at 200% zoom.

## 9. Things to look up (search terms)

- MDN: "Your first WebExtension", "sidebar_action", "chrome_url_overrides newtab", "bookmarks.getTree", "browser.i18n getMessage", "theme manifest key", "runtime.sendMessage"
- "CSS logical properties RTL", "dir rtl Arabic web design"
- "web-ext run"
- "WCAG contrast checker"

## 10. Done when

- [ ] Every screen in section 3 exists in English **and** Egyptian Arabic, RTL checked
- [ ] Blocked page shows the right care text and safe link for `scam`, `values`, `piracy`, `generic`
- [ ] Help screen shows 16328 / 16000 first (scenario 6)
- [ ] Can't-check page works with the AI PC off (scenario 7)
- [ ] Sidebar ledger shows the same text as the parent dashboard and lets the teen add a note (scenario 8)
- [ ] Pairing screen works with Task 4's background and Task 2's dashboard
- [ ] Theme, icons and AEGIS branding handed to Hany for the build

**Cut list if behind (in order):** custom new-tab page (keep Firefox's) → rate-limited page (reuse can't-check with a different line) → theme polish → teen notice (one line on the pairing screen instead).

## 11. Open questions

- `[OPEN]` Restyle vs rebuild tabs and bookmarks (section 2). Proposal: restyle.
- `[OPEN]` Design guidelines (fonts, colours, shapes) from the teammate: until they arrive, keep CSS in one `theme.css` with variables so a restyle takes minutes.
- `[OPEN]` Message names with Task 4 ([brief_task4.md § 5](brief_task4.md#5-messages-between-the-ui-t3-and-the-background-t4)).
- `[OPEN]` Should the teen be able to open the ledger from the toolbar too, not just the sidebar?
