"""Service-level config loading from .env and process environment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict


def _load_env_file(env_path: Path) -> Dict[str, str]:
    data: Dict[str, str] = {}
    if not env_path.exists():
        return data
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def load_runtime_env(base_dir: Path) -> Dict[str, str]:
    merged = {}
    merged.update(_load_env_file(base_dir / ".env"))
    merged.update(os.environ)
    return merged


def setup_environment(env: Dict[str, str]) -> None:
    """Set up OS environment variables for HF_TOKEN, GPU, and other configurations.
    
    This must be called BEFORE importing ML models to ensure:
    - HF_TOKEN is available for model authentication
    - CUDA settings are configured
    - Memory limits are set
    """
    
    # Set HF_TOKEN for Hugging Face model access
    if "HF_TOKEN" in env and env["HF_TOKEN"]:
        os.environ["HF_TOKEN"] = env["HF_TOKEN"]
        print("[+] HF_TOKEN configured from .env")
    
    # Set CUDA visibility if specified
    if "CUDA_VISIBLE_DEVICES" in env:
        os.environ["CUDA_VISIBLE_DEVICES"] = env["CUDA_VISIBLE_DEVICES"]
        print(f"[+] CUDA_VISIBLE_DEVICES set to: {env['CUDA_VISIBLE_DEVICES']}")
    
    # Suppress TensorFlow warnings if TF is used
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    
    # Configure PyTorch memory settings for better GPU usage
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "max_split_size_mb:512")
    
    # Suppress transformers warnings
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    
    # Configure tokenizer download/cache directory if specified
    if "HUGGINGFACE_HUB_CACHE" in env:
        os.environ["HUGGINGFACE_HUB_CACHE"] = env["HUGGINGFACE_HUB_CACHE"]
        print(f"[+] HuggingFace cache directory set")


