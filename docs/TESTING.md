# Verification

Run `python -m unittest discover -s tests -v` and `python scripts/check_public.py` after staging. Check `git diff --cached --check` and inspect the diff. The scanner is a guardrail and needs human review.

Stage 0 local hardware checks on Windows x64 with Python 3.12.3, MSVC 14.38, CMake 3.31.6, Ninja 1.12.1 and CUDA Toolkit 12.1 compiled a test kernel and returned 42 as expected. ADB 36 reported an authorized ARM64 device. No model launched during inventory. Laptop SSH was unreachable. Full commands and paths remain in the private report. CI does not validate hardware.
