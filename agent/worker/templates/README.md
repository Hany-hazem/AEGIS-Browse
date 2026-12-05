# Official judge chat templates (vendored)

The worker renders these templates itself and sends the finished prompt to llama-server's `/completion`
endpoint, so the output never depends on the template embedded in a community GGUF (decisions ADR-07).

| File | Source | Licence |
|---|---|---|
| `qwen3guard_gen.jinja` | `chat_template` in `Qwen/Qwen3Guard-Gen-4B/tokenizer_config.json` | Apache-2.0 |
| `nemotron35_content_safety.jinja` | `nvidia/nemotron-3.5-content-safety/chat_template.jinja` | OpenMDW-1.1 + Gemma Terms of Use |

Do not edit them. To update, copy the new file from the official repo and re-run the parity check.
