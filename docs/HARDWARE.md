# Hardware notes (Apple Silicon / M4 Pro)

## Expected path

1. Install base deps + optional `.[rtm]` / `.[coreml]`.
2. Run `python scripts/hw_m4_probe.py` — reports chip, onnxruntime providers, CoreML availability.
3. Fast mode uses MediaPipe (CPU/GPU via TFLite).
4. Quality can use ONNX Runtime; on macOS ARM prefer CoreMLExecutionProvider when a converted model exists.

## What this repo cannot claim without a live M4 Pro run

- Exact FPS for Heavy vs RTMW3D on your machine.
- CoreML numerical parity until `pose.mlpackage` is verified.

Place probe JSON output under `benchmarks/results/` when you run on device.
