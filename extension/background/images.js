// NSFWJS image check (brief Task 4 §4.9), run once in the background page instead of in every tab.
// The content script sends image addresses; this fetches each image here (no cookies), scores it and returns only
// the scores. Thresholds are the brief's [OPEN] item: Porn + Hentai >= 0.6, or Sexy >= 0.85, is blurred.
const AegisImages = (() => {
  "use strict";
  const MAX_IMAGES = 12;
  let modelP = null;

  function model() {
    if (!modelP) { const t0 = Date.now(); modelP = nsfwjs.load().then((m) => { console.info(`AEGIS image model ready in ${Date.now() - t0} ms, backend ${tf.getBackend()}`); return m; }).catch((e) => { modelP = null; throw e; }); }  // bundled MobileNetV2
    return modelP;
  }

  function flagged(p) {
    return (p.Porn || 0) + (p.Hentai || 0) >= 0.6 || (p.Sexy || 0) >= 0.85;
  }

  async function scoreOne(m, src) {
    const r = await fetch(src, { credentials: "omit", cache: "force-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const bmp = await createImageBitmap(await r.blob());
    try {
      const preds = await m.classify(bmp);
      return Object.fromEntries(preds.map((x) => [x.className, x.probability]));
    } finally {
      bmp.close();
    }
  }

  // srcs -> {results: [{flagged, top}|null], signals: image_signals for /v1/classify}
  async function scan(srcs, budgetMs) {
    const deadline = Date.now() + budgetMs;
    const results = [], classes = {};
    let checked = 0, blurred = 0, error = null;
    let m;
    try { m = await model(); } catch (e) { console.warn("AEGIS image model failed to load:", e); return { results: [], signals: null, error: String(e) }; }
    for (const src of srcs.slice(0, MAX_IMAGES)) {
      if (Date.now() > deadline) { error = error || "time budget used"; results.push(null); continue; }
      try {
        const p = await scoreOne(m, src);
        const top = Object.entries(p).sort((a, b) => b[1] - a[1])[0][0];
        const f = flagged(p);
        checked++; if (f) blurred++;
        classes[top] = (classes[top] || 0) + 1;
        results.push({ flagged: f, top });
      } catch (e) {
        console.warn("AEGIS image check failed:", e);
        error = error || String(e);
        results.push(null);
      }
    }
    return { results, signals: checked ? { images_checked: checked, blurred, classes } : null, error };
  }

  return { scan, warm: () => model().catch(() => {}), flagged };
})();
