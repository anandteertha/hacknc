"""GPU detection and configuration utilities."""

from __future__ import annotations

import os
import sys
from typing import Tuple, Dict, Any


def detect_gpu_availability() -> Tuple[bool, str, str]:
    """Detect GPU availability and return (has_gpu, device_type, device_info).
    
    Returns:
        Tuple of:
        - has_gpu: Whether GPU is available and usable
        - device_type: 'cuda', 'mps' (Metal Performance Shaders), or 'cpu'
        - device_info: Human-readable device information
    """
    try:
        import torch
        
        # Check NVIDIA CUDA
        if torch.cuda.is_available():
            gpu_count = torch.cuda.device_count()
            device_name = torch.cuda.get_device_name(0)
            capability = torch.cuda.get_device_capability(0)
            vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            
            info = (
                f"NVIDIA GPU (GPU 0): {device_name} | "
                f"Compute Capability: {capability[0]}.{capability[1]} | "
                f"VRAM: {vram_gb:.1f} GB | "
                f"Total GPUs: {gpu_count}"
            )
            return True, "cuda", info
        
        # Check Apple Metal Performance Shaders (M1/M2/M3 Macs)
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            try:
                # Test if MPS actually works
                test = torch.randn(1).to("mps")
                info = (
                    "Apple Metal Performance Shaders (MPS) - "
                    "M1/M2/M3 Mac GPU acceleration"
                )
                return True, "mps", info
            except Exception:
                pass
        
        return False, "cpu", "No GPU detected, using CPU"
    
    except ImportError:
        return False, "cpu", "PyTorch not installed, using CPU"
    except Exception as e:
        return False, "cpu", f"GPU detection error: {str(e)}"


def get_device_string(use_gpu: bool = True, force_cpu: bool = False) -> str:
    """Get PyTorch device string.
    
    Args:
        use_gpu: Whether to try using GPU
        force_cpu: Force CPU usage even if GPU available
    
    Returns:
        PyTorch device string ('cuda', 'mps', or 'cpu')
    """
    if force_cpu or not use_gpu:
        return "cpu"
    
    has_gpu, device_type, _ = detect_gpu_availability()
    return device_type if has_gpu else "cpu"


def get_torch_device_id(device_type: str) -> int:
    """Get PyTorch device ID for use with transformers models.
    
    Args:
        device_type: Device type from get_device_string()
    
    Returns:
        Device ID (0 for GPU, -1 for CPU)
    """
    return 0 if device_type in ("cuda", "mps") else -1


def log_gpu_status(use_gpu: bool = True, force_cpu: bool = False) -> None:
    """Log GPU detection and configuration status."""
    has_gpu, device_type, device_info = detect_gpu_availability()
    
    print("\n" + "="*70)
    print("GPU CONFIGURATION STATUS")
    print("="*70)
    
    if force_cpu:
        print("[!] CPU-ONLY mode forced (--cpu-only flag)")
        print(f"    Fallback: {device_info}")
    elif not use_gpu:
        print("[!] GPU disabled in settings")
        print(f"    Using: {device_info}")
    else:
        if has_gpu:
            print(f"[OK] GPU DETECTED AND ENABLED")
            print(f"     {device_info}")
        else:
            print(f"[!] GPU NOT AVAILABLE")
            print(f"     {device_info}")
    
    # Check environment variables
    if os.environ.get("CUDA_VISIBLE_DEVICES"):
        print(f"\n    CUDA_VISIBLE_DEVICES: {os.environ['CUDA_VISIBLE_DEVICES']}")
    
    if os.environ.get("PYTORCH_CUDA_ALLOC_CONF"):
        print(f"    PYTORCH_CUDA_ALLOC_CONF: {os.environ['PYTORCH_CUDA_ALLOC_CONF']}")
    
    # Check HF_TOKEN
    if os.environ.get("HF_TOKEN"):
        masked_token = os.environ["HF_TOKEN"][:10] + "..." if len(os.environ["HF_TOKEN"]) > 10 else "***"
        print(f"\n[+] HF_TOKEN configured: {masked_token}")
    else:
        print(f"\n[!] HF_TOKEN not configured (may limit model access)")
    
    print("="*70 + "\n")


def get_device_config() -> Dict[str, Any]:
    """Get complete device configuration.
    
    Returns:
        Dict with device details including GPU info, memory, etc.
    """
    has_gpu, device_type, device_info = detect_gpu_availability()
    
    config = {
        "has_gpu": has_gpu,
        "device_type": device_type,
        "device_info": device_info,
        "hf_token_configured": bool(os.environ.get("HF_TOKEN")),
    }
    
    if has_gpu and device_type == "cuda":
        try:
            import torch
            config["gpu_memory_gb"] = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            config["gpu_count"] = torch.cuda.device_count()
        except Exception:
            pass
    
    return config
