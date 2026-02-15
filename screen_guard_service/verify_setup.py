#!/usr/bin/env python
"""Verify GPU and HF_TOKEN configuration."""

import sys
from pathlib import Path

# Add to path
sys.path.insert(0, str(Path(__file__).parent))

from service_config import load_runtime_env, setup_environment

def main():
    print("="*60)
    print("SCREEN GUARD SERVICE - GPU & ENVIRONMENT SETUP")
    print("="*60)
    print()
    
    # Load config from .env
    base_dir = Path(__file__).parent
    env = load_runtime_env(base_dir)
    
    print("Environment Configuration from .env:")
    print("-" * 60)
    print(f"  HF_TOKEN configured: {bool(env.get('HF_TOKEN'))}")
    if env.get("HF_TOKEN"):
        masked = env["HF_TOKEN"][:10] + "..."
        print(f"    Token: {masked}")
    
    print(f"  MONITOR_MODE: {env.get('MONITOR_MODE', 'auto')}")
    print(f"  MONITOR_ENSEMBLE_ALL: {env.get('MONITOR_ENSEMBLE_ALL', 'true')}")
    print(f"  MONITOR_MIN_CONFIDENCE: {env.get('MONITOR_MIN_CONFIDENCE', '0.80')}")
    print(f"  MONITOR_FOCUS_PROFILE: {env.get('MONITOR_FOCUS_PROFILE', 'pii_full')}")
    print()
    
    # Setup environment variables
    print("Setting up OS environment variables...")
    setup_environment(env)
    print()
    
    # Check GPU availability
    print("GPU Detection:")
    print("-" * 60)
    try:
        from gpu_utils import detect_gpu_availability, get_device_config
        
        has_gpu, device_type, device_info = detect_gpu_availability()
        config = get_device_config()
        
        print(f"  GPU Available: {has_gpu}")
        print(f"  Device Type: {device_type.upper()}")
        print(f"  Details: {device_info}")
        
        if config.get("gpu_memory_gb"):
            print(f"  Total VRAM: {config['gpu_memory_gb']:.1f} GB")
        if config.get("gpu_count"):
            print(f"  GPU Count: {config['gpu_count']}")
        
        print()
        print("HuggingFace Configuration:")
        print("-" * 60)
        print(f"  HF_TOKEN configured: {config.get('hf_token_configured')}")
        
    except Exception as e:
        print(f"  Error during GPU detection: {e}")
        import traceback
        traceback.print_exc()
    
    print()
    print("="*60)
    print("Setup complete. Ready to run Screen Guard Service!")
    print("="*60)

if __name__ == "__main__":
    main()
