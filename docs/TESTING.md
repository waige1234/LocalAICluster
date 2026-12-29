# Verification

Run `python -m unittest discover -s tests -v` and `python scripts/check_public.py` after staging. Check `git diff --cached --check` and inspect the diff. The scanner is a guardrail and needs human review.

Stage 0 local hardware checks on Windows x64 with Python 3.12.3, MSVC 14.38, CMake 3.31.6, Ninja 1.12.1 and CUDA Toolkit 12.1 compiled a test kernel and returned 42 as expected. ADB 36 reported an authorized ARM64 device. No model launched during inventory. Laptop SSH was unreachable. Full commands and paths remain in the private report. CI does not validate hardware.

### Stage 1 · Local CPU and loopback

The first Windows build hit MSVC C1001 in the PEG overload. The fetch helper explicitly names the initializer list type and the affected build now passes. Four runtime unit tests check allowed arguments, placement records and corrupt files. Three runs per configuration with SmolLM2 135M Q4_K_M, context 512, seed 42, greedy decoding, prompt caching disabled and 16 output tokens each. Each answer contained the expected city. Other compilation was active. Treat performance as a smoke check.

|CPU mode|Readiness s|Median first output ms|Prefill tok/s|Decode tok/s|Total request s|
|---|---:|---:|---:|---:|---:|
|Local|0.84|113|44.6|38.9|0.49|
|Loopback remote|0.58|125|41.4|31.6|0.60|
|Loopback default|0.77|145|36.5|30.8|0.65|
|Loopback split|0.59|124|41.0|30.2|0.62|

The three remote configurations produced graph work events. All four modes produced matching first completion digests. The worker and host were on the same computer.
