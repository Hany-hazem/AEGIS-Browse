# Vendored libraries (bundled, never loaded from a CDN at run time)

| File | Package | Version | License |
|---|---|---|---|
| `tf.min.js` | `@tensorflow/tfjs` (dist/tf.min.js) | 4.22.0 | Apache-2.0 (notice in the file header) |
| `nsfwjs.min.js` | `nsfwjs` (dist/browser/nsfwjs.min.js) | 4.3.0 | MIT (`LICENSE.nsfwjs`) |
| `mobilenet_v2/*.min.js` | `nsfwjs` (dist/models/mobilenet_v2, the default 224px model; must load before `nsfwjs.min.js`) | 4.3.0 | MIT (`LICENSE.nsfwjs`) |

Installed from npm on 7 Dec 2026 with `npm install --ignore-scripts nsfwjs @tensorflow/tfjs`.

**Patched:** `tf.min.js` has two `Function(...)` calls that the extension's content security policy blocks (no
`unsafe-eval`), which stopped TensorFlow.js from loading. They are replaced with the equivalent plain code:
`Function("return this")()` → `globalThis`, and `Function("r","regeneratorRuntime = r")(t)` →
`globalThis.regeneratorRuntime=t`. A third (`Function('return require(...)')`) is in a try/catch and only runs in Node.
