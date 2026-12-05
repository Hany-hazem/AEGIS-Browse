# Research notes (5 Dec 2026)

Primary sources were read by research agents and the key claims re-checked by a critic agent. "Unverified" means we could not confirm it and must measure it.

## Model choices

| Role | Choice | Why | Rejected |
|---|---|---|---|
| System 2, Digest | **Qwen4-35B-A3B** UD-Q5_K_XL (local) | Hany's choice; measured working with JSON schema, thinking off ([measurements](measurements.md)) | — |
| Harm judge 1 | **Qwen3Guard-Gen-4B** Q6_K | Apache-2.0, ungated, 119 languages incl. Arabic (Arabic prompt F1 84.8 strict, response 78.6) | 8B (VRAM), 0.6B (weaker) |
| Harm judge 2 | **NVIDIA Nemotron 3.5 Content Safety** (4B, Gemma-3 base) Q6_K | Different vendor and base model from Qwen; trained on 12 languages **incl. Arabic**; custom policy support; Aegis 2.0 taxonomy has Fraud/Deception, Harassment, Self-harm | Llama Guard 3/4 (gated, no Arabic), ShieldGemma (gated, English), Granite Guardian (English only), gpt-oss-safeguard-20b (~16 GB VRAM) |
| Judge 2 fallback | Llama-3.1-Nemotron-Safety-Guard-8B-v3 | Arabic, 23 categories, JSON output | — |
| Injection | **Horizon-Labs/prompt-injection-guard-base** (mmBERT, ~308M) @ `d5d8ba8814` | Apache-2.0, ungated, built for indirect injection in web content, long context | Prompt Guard 2 (gated, Arabic not evaluated, DeBERTa can't run in llama.cpp), protectai v2 (English only, archived) |

## Facts that shaped the design

**Qwen3Guard-Gen** ([model card](https://huggingface.co/Qwen/Qwen3Guard-Gen-4B), [tech report](https://arxiv.org/abs/2510.14276))
- Labels `Safe` / `Controversial` / `Unsafe`. Categories: Violent, Non-violent Illegal Acts, Sexual Content or Sexual Acts, PII, Suicide & Self-Harm, Unethical Acts, Politically Sensitive Topics, Copyright Violation, Jailbreak (prompt mode only).
- **No scam, alcohol, dating, gambling or bullying category.** Bullying → Unethical Acts (its definition includes harassment). Scam → probably Non-violent Illegal Acts (unverified; measure). Hence the crosswalk (ADR-08).
- Output: `Safety: …\nCategories: …` (+ `Refusal: …` in response mode). Mode is picked by the role of the last message.
- Loose-mode Arabic F1 is ~40, so we use strict mode.
- "Politically Sensitive Topics" means false claims about governments etc., per Chinese policy; our values layer decides instead.

**Nemotron 3.5 Content Safety** ([model card](https://huggingface.co/nvidia/nemotron-3.5-content-safety))
- Gemma-3-4B-it + merged LoRA, June 2026. Languages: EN, AR, DE, ES, FR, HI, JA, TH, NL, IT, KO, ZH. No per-language Arabic metric, nothing on Egyptian dialect.
- Custom policy through `chat_template_kwargs`. The GGUF is community-made (mradermacher), so the template must pass a parity check (ADR-07).
- Licence: OpenMDW-1.1 + Gemma terms (the NVIDIA blog says NVIDIA Open Model License; cite both).

**Gated models.** `meta-llama/Llama-Prompt-Guard-2-86M`, `meta-llama/Llama-Guard-3-1B`, `google/shieldgemma-2b` returned **403** with Hany's token on 5 Dec. Meta's form asks for legal name and date of birth and can't be edited.

**llama.cpp** ([server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md))
- Qwen4 support merged 3 Dec (PR #33626). Open bugs: `reasoning_effort: off` alone → HTTP 500 (#33743), tool-call parser (#33752), MTP crashes (#33673). We use json_schema output, `enable_thinking: false`, no tools, no MTP.
- `response_format: json_schema` is enforced by grammar. `--n-cpu-moe`, `-ts`, `-dev`, `--no-slots`, `-lv` exist in the local build.
- llama.cpp can't serve DeBERTa classifiers.

**Hosting**
- Render free ([docs](https://render.com/docs/free)): sleeps after 15 min without inbound traffic; HTTP requests **and WebSocket messages** count. ~1 min cold start. 0.1 CPU / 512 MB. 750 h/month per workspace. Ephemeral disk. Default Python 3.14.
- Neon free ([pricing](https://neon.com/pricing)): 100 CU-h/month, autosuspend 5 min, `-pooler` URL is PgBouncer transaction mode.
- Cloudflare R2 free: 10 GB, 1M/10M ops. (Not used, ADR-18.)
- OpenRouter `:free` ([limits](https://openrouter.ai/docs/api-reference/limits)): 20 req/min, **50 req/day** below $10 lifetime credit, 1000/day above.
- Google's unpaid tier (serves `gemma-4-*:free`) may use inputs for training and human review and requires users 18+ ([terms](https://aistudio.google.com/docs/terms)), so it is unfit for minors' page text.

## Still unverified (measure, don't assume)

- Arabic/Egyptian-dialect accuracy of every model on real web pages.
- Whether Qwen3Guard labels a scam page Unsafe, and in which category.
- Whether the Nemotron GGUF applies the custom policy correctly.
- Horizon-Labs guard recall on Arabic.
- Render free in Frankfurt; Egypt→Render round trip; whether ping frames (vs JSON messages) keep Render awake.
- Which OpenRouter `:free` models still answer with `data_collection: deny`.
