# Vendored libraries (bundled, never loaded from a CDN at run time)

| File | Package | Version | License |
|---|---|---|---|
| `tf.min.js` | `@tensorflow/tfjs` (dist/tf.min.js) | 4.22.0 | Apache-2.0 (notice in the file header) |
| `nsfwjs.min.js` | `nsfwjs` (dist/browser/nsfwjs.min.js) | 4.3.0 | MIT (`LICENSE.nsfwjs`) |
| `Readability.js` | `@mozilla/readability` (Readability.js; content script, before `content/cover.js`) | 0.6.0 | Apache-2.0 (`LICENSE.readability`) |
| `mobilenet_v2/*.min.js` | `nsfwjs` (dist/models/mobilenet_v2, the default 224px model; must load before `nsfwjs.min.js`) | 4.3.0 | MIT (`LICENSE.nsfwjs`) |

Installed from npm on 7 Dec 2026 with `npm install --ignore-scripts nsfwjs @tensorflow/tfjs`. Readability: the npm tarball `readability-0.6.0.tgz` (integrity `sha512-juG5VWh4…` matched the registry), file unchanged, SHA-256 `34dcab3d0832d0019f02990eed6b6124e029e8c32b9f0c6f2550544ff8dff174`.

The UT1 lists in `../lists/ut1/` are data, not code: see `../lists/ut1/ut1.json` (source, CC BY-SA 4.0, counts) and `../tools/build_ut1.py`.

**Patched:** `tf.min.js` has two `Function(...)` calls that the extension's content security policy blocks (no
`unsafe-eval`), which stopped TensorFlow.js from loading. They are replaced with the equivalent plain code:
`Function("return this")()` → `globalThis`, and `Function("r","regeneratorRuntime = r")(t)` →
`globalThis.regeneratorRuntime=t`. A third (`Function('return require(...)')`) is in a try/catch and only runs in Node.
