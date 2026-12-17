# Install & optional backends

## Base (required)

```bash
brew install python@3.12 ffmpeg   # macOS
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
motionlib doctor
```

## Optional extras (licenses)

| Extra | Package | License | Purpose |
|---|---|---|---|
| RTM / RTMW3D | `pip install -e '.[rtm]'` then `motionlib models download rtmpose` | Apache-2.0 | ONNX body pose |
| rtmlib | `pip install --no-deps rtmlib==0.0.16` | Apache-2.0 / MIT | Convenience loader |
| Mink | `pip install -e '.[mink]'` | Apache-2.0 | Full IK / collisions (needs MuJoCo model XML — not bundled) |
| CoreML | `pip install -e '.[coreml]'` on Apple Silicon | Apple / Apache | Convert ONNX → mlpackage |
| TRAM | User install + SMPL assets | MIT + **SMPL license** | World body+camera — **not vendored** |
| HOLD | Optional user install | MIT | Hand–object reconstruction — pluggable only |
| GVHMR | **Excluded** | Commercial | Do not add as a dependency |

## RTMW3D weights

```bash
motionlib models download rtmpose
# Optional: place a dedicated RTMW3D ONNX at ~/.motionlib/models/rtmw3d.onnx
```

Without weights, Quality/Production fall back to the spatial MediaPipe path.

## TRAM / SMPL

1. Obtain TRAM per upstream MIT repo instructions.
2. Obtain SMPL body model under its own license (not redistributed here).
3. Place checkpoints under `~/.motionlib/models/tram/`.
4. `motionlib backends` should list `tram` as available when import + folder exist.

## CoreML on Apple Silicon

```bash
python scripts/convert_coreml.py ~/.motionlib/models/rtmpose-m.onnx ~/.motionlib/models/pose.mlpackage
python scripts/hw_m4_probe.py
```

## AI tagging (semantic / auto tags)

Tagging sends **six JPEG frames** from the clip to a vision chat API. Pose backends
(RTMW3D, MediaPipe, …) are separate and stay local.

### Cloud (OpenRouter) — no local vision model needed

```bash
export OPENROUTER_API_KEY="sk-or-…"
# optional — defaults shown:
export MOTIONLIB_CLOUD_MODEL="openai/gpt-4o-mini"
# export MOTIONLIB_OPENROUTER_BASE_URL="https://openrouter.ai/api/v1"
# export MOTIONLIB_TAG_BACKEND="auto"   # auto|cloud|local

motionlib tag <ID>                    # uses OpenRouter when key is set
motionlib tag <ID> --send-six-frames-to-openrouter   # force cloud
motionlib doctor                      # shows tagging.would_use / openrouter_key_set
```

### Local (Ollama)

```bash
# Ollama running on :11434 with a vision model
export MOTIONLIB_MODEL="qwen2.5vl:7b"
# export MOTIONLIB_OLLAMA_BASE_URL="http://127.0.0.1:11434/v1"
# unset OPENROUTER_API_KEY   # or:
export MOTIONLIB_TAG_BACKEND=local
motionlib tag <ID> --local
```

### Selection rules

| Condition | Backend |
|---|---|
| `--send-six-frames-to-openrouter` | OpenRouter |
| `--local` | Ollama |
| `MOTIONLIB_TAG_BACKEND=cloud` | OpenRouter (needs key) |
| `MOTIONLIB_TAG_BACKEND=local` | Ollama |
| `auto` (default) + `OPENROUTER_API_KEY` set | OpenRouter |
| `auto` + no key | Ollama |

Never commit API keys. Studio UI still asks before cloud sends.
