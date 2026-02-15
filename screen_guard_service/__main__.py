"""
Single-command service launcher with GPU and HF_TOKEN support.

Run:
  python3 -m screen_guard_service

Environment Setup (.env file):
  HF_TOKEN=your_huggingface_token
  MONITOR_CPU_ONLY=false  (set to true to force CPU-only)
  CUDA_VISIBLE_DEVICES=0  (optional: specify which GPU to use)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure current directory is in path for local imports
base_dir = Path(__file__).resolve().parent
if str(base_dir) not in sys.path:
    sys.path.insert(0, str(base_dir))

try:
    from .service_config import load_runtime_env, setup_environment
except ImportError:
    from service_config import load_runtime_env, setup_environment


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _build_argv(env: dict) -> list[str]:
    mode = env.get("MONITOR_MODE", "auto")
    argv = [
        "run_monitor.py",
        "--mode", mode,
        "--platforms", env.get("MONITOR_PLATFORMS", "zoom,slack"),
        "--scan-interval", env.get("MONITOR_SCAN_INTERVAL", "1.5"),
        "--check-interval", env.get("MONITOR_CHECK_INTERVAL", "3"),
        "--min-confidence", env.get("MONITOR_MIN_CONFIDENCE", "0.8"),
        "--focus-profile", env.get("MONITOR_FOCUS_PROFILE", "pii_full"),
        "--output-dir", env.get("MONITOR_OUTPUT_DIR", "monitor_output"),
        "--target-os", env.get("MONITOR_TARGET_OS", "auto"),
    ]
    if _truthy(env.get("MONITOR_ENSEMBLE_ALL", "true")):
        argv.append("--ensemble-all")
    if _truthy(env.get("MONITOR_ENABLE_DESKTOP_NOTIFICATIONS", "false")):
        argv.append("--desktop-notifications")
    if _truthy(env.get("MONITOR_CPU_ONLY", "false")):
        argv.append("--cpu-only")
    if _truthy(env.get("MONITOR_DISABLE_ADAPTIVE_CONTEXT", "false")):
        argv.append("--disable-adaptive-context")
    if _truthy(env.get("MONITOR_DISABLE_BERT_ENRICHMENT", "false")):
        argv.append("--disable-bert-enrichment")
    return argv


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    os.chdir(base_dir)

    # Load environment variables from .env file FIRST
    # This ensures HF_TOKEN is available before any module imports
    env = load_runtime_env(base_dir)
    
    # Set up OS environment (HF_TOKEN, GPU settings, etc.)
    setup_environment(env)
    
    argv = _build_argv(env)

    # Preserve explicit CLI overrides if provided after module invocation.
    # Example: python3 -m screen_guard_service --mode manual
    if len(sys.argv) > 1:
        argv.extend(sys.argv[1:])

    sys.argv = argv
    try:
        from .run_monitor import main as run_main
    except ImportError:
        from run_monitor import main as run_main
    run_main()


if __name__ == "__main__":
    main()

