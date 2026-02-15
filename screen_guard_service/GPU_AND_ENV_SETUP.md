# GPU & Environment Configuration Guide

## Overview

The Screen Guard Service now includes enhanced GPU support and proper HuggingFace token (HF_TOKEN) configuration. This guide explains the setup and verification process.

## Key Improvements

1. **HF_TOKEN Configuration**: Automatically loaded from `.env` file before any model imports
2. **GPU Detection**: Automatic detection of NVIDIA CUDA, Apple MPS, and CPU fallback
3. **Environment Setup**: Proper configuration of PyTorch, transformers, and TensorFlow settings
4. **Windows Compatibility**: Fixed Unicode encoding issues for Windows terminals

## Configuration

### 1. Environment Variables (.env file)

Create or update `.env` file in the `screen_guard_service/` directory:

```dotenv
# REQUIRED: HuggingFace API token for model access
HF_TOKEN=hf_your_actual_token_here

# OPTIONAL: GPU Configuration
# Set to true to force CPU-only mode
# MONITOR_CPU_ONLY=false

# OPTIONAL: Specify which NVIDIA GPUs to use (comma-separated)
# CUDA_VISIBLE_DEVICES=0
# or CUDA_VISIBLE_DEVICES=0,1  (for multiple GPUs)

# OPTIONAL: Custom HuggingFace cache directory
# HUGGINGFACE_HUB_CACHE=/custom/cache/path
```

### 2. Get HuggingFace Token

1. Visit: https://huggingface.co/settings/tokens
2. Create a new token (or use existing)
3. Add to `.env`: `HF_TOKEN=hf_your_token_here`

The token is required for:
- Accessing private/gated models
- Avoiding rate limiting
- Extended model downloads without queueing

### 3. GPU Detection & Setup

#### NVIDIA CUDA Setup

**Requirements:**
- NVIDIA GPU (GeForce RTX, Tesla, A100, etc.)
- NVIDIA CUDA Toolkit 11.8+
- NVIDIA cuDNN
- PyTorch with CUDA support

**Installation (Windows):**

```powershell
# 1. Install PyTorch with CUDA support
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# 2. Verify CUDA availability
python -c "import torch; print(f'CUDA Available: {torch.cuda.is_available()}'); print(f'GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"None\"}')"
```

**Installation (macOS with Apple Silicon):**

```bash
# PyTorch automatically uses Metal Performance Shaders (MPS) on M1/M2/M3
pip install -r requirements.txt
```

#### Verify GPU Setup

```powershell
# Check if GPU is detected
python -c "
import torch
from gpu_utils import detect_gpu_availability, log_gpu_status

has_gpu, device_type, info = detect_gpu_availability()
print(f'GPU Available: {has_gpu}')
print(f'Device: {device_type}')
print(f'Details: {info}')

log_gpu_status()
"
```

Expected output with GPU:
```
[OK] GPU DETECTED AND ENABLED
     NVIDIA GPU (GPU 0): NVIDIA GeForce RTX 3090 | Compute Capability: 8.6 | VRAM: 24.0 GB | Total GPUs: 1

[+] HF_TOKEN configured: hf_UDfmie...
```

Expected output without GPU:
```
[!] GPU NOT AVAILABLE
    No GPU detected, using CPU

[!] HF_TOKEN not configured (may limit model access)
```

## Running the Service

### Basic Usage

```powershell
# Run with default settings (auto mode, GPU enabled if available)
python -m screen_guard_service

# Run in manual mode (user controls when to scan)
python -m screen_guard_service --mode manual

# Force CPU-only (disable GPU)
python -m screen_guard_service --cpu-only

# With custom settings
python -m screen_guard_service --mode auto --scan-interval 2.0 --min-confidence 0.7
```

### Configuration via Environment Variables

All `.env` variables are loaded automatically:

```powershell
# This automatically sets all MONITOR_* settings from .env
python -m screen_guard_service
```

`.env` configuration examples:

```dotenv
# Enable full ensemble detection
MONITOR_ENSEMBLE_ALL=true

# Use broader PII detection
MONITOR_FOCUS_PROFILE=pii_full

# Scan every 1.5 seconds
MONITOR_SCAN_INTERVAL=1.5

# Higher confidence (fewer false positives)
MONITOR_MIN_CONFIDENCE=0.85

# Enable BERT enrichment
# MONITOR_DISABLE_BERT_ENRICHMENT=false

# Monitor specific platforms
MONITOR_PLATFORMS=zoom,slack
```

## Performance Optimization

### GPU Performance Tips

1. **Use GPU when available** (default):
   ```powershell
   python -m screen_guard_service
   # vs
   python -m screen_guard_service --cpu-only
   ```
   **Speed difference**: ~10-15x faster with GPU

2. **Adjust model size** (internal):
   - `small`: ~10ms per frame (lower accuracy)
   - `medium`: ~20-30ms per frame (balanced)
   - `large`: ~50-100ms per frame (highest accuracy)

3. **Set confidence threshold**:
   - Higher (0.85-0.95): Fewer false positives, may miss some detections
   - Lower (0.6-0.7): More detections, more false positives

4. **Select focus profile**:
   - `pii_core`: Only critical data (SSN, CC, keys) - ~5ms
   - `pii_full`: Extended PII (emails, phone) - ~20ms
   - `all`: All patterns - ~50ms

### Memory Usage

Default PyTorch settings in `.env` setup:
```
PYTORCH_CUDA_ALLOC_CONF=max_split_size_mb:512
```

This limits GPU memory fragmentation. Adjust if needed:
- Lower value (256): More frequent memory ops, less fragmentation
- Higher value (1024): Faster but more fragmentation

### Multi-GPU Setup

```powershell
# Use GPU 0 only
$env:CUDA_VISIBLE_DEVICES="0"
python -m screen_guard_service

# Use GPUs 0 and 1
$env:CUDA_VISIBLE_DEVICES="0,1"
python -m screen_guard_service

# Use all GPUs
# (remove CUDA_VISIBLE_DEVICES setting)
```

## Troubleshooting

### Issue: "No module named 'torch'"

**Solution**: Install PyTorch with GPU support
```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu118
```

### Issue: "CUDA out of memory"

**Solutions**:
1. Use CPU-only mode: `--cpu-only`
2. Reduce model size: use `small` instead of `medium`
3. Increase PyTorch memory allocation quantum:
   ```powershell
   $env:PYTORCH_CUDA_ALLOC_CONF="max_split_size_mb:256"
   ```

### Issue: "HF_TOKEN not found" errors

**Solution**: Add HF_TOKEN to `.env`
```dotenv
HF_TOKEN=hf_your_token_here
```

Or set environment variable:
```powershell
$env:HF_TOKEN="hf_your_token_here"
python -m screen_guard_service
```

### Issue: GPU not detected despite installation

**Debugging steps**:
```powershell
# 1. Check PyTorch installation
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"

# 2. Update GPU drivers (NVIDIA)
# Download from: https://www.nvidia.com/Download/driverDetails.aspx

# 3. Verify CUDA installation
python -c "import torch; print(torch.version.cuda)"

# 4. Run full diagnostic
python -c "
from gpu_utils import detect_gpu_availability, get_device_config
has_gpu, dtype, info = detect_gpu_availability()
config = get_device_config()
print(f'Config: {config}')
"
```

## Architecture

### Module Initialization Flow

```
1. __main__.py
   ├─ load_runtime_env() → reads .env file
   ├─ setup_environment() → sets OS environ vars (HF_TOKEN first)
   ├─ build_argv() → creates CLI args from .env
   └─ run_monitor.main()

2. run_monitor.py
   ├─ check_dependencies()
   └─ RealTimeScreenShareMonitor()
       ├─ ModernMLScanner()
       │   ├─ get_device_string() → detects GPU
       │   ├─ _init_ocr() → EasyOCR with GPU
       │   └─ _init_nlp_models() → transformers models on GPU
       └─ StartupRecorder()

3. service_config.py::setup_environment()
   ├─ os.environ["HF_TOKEN"] ← from .env
   ├─ os.environ["CUDA_VISIBLE_DEVICES"] ← optional
   ├─ os.environ["PYTORCH_CUDA_ALLOC_CONF"]
   └─ Other ML library configurations
```

### Key Components

- **service_config.py**: Environment variable loading and setup
- **gpu_utils.py**: GPU detection and configuration utilities
- **modern_ml_scanner.py**: ML-based detection with GPU support
- **realtime_monitor.py**: Real-time monitoring orchestration

## Testing

### Quick Verification

```powershell
# 1. Test environment setup
python -c "import os; print(f'HF_TOKEN: {os.environ.get(\"HF_TOKEN\", \"NOT SET\")}')"

# 2. Test GPU detection
python -c "
from screen_guard_service.gpu_utils import detect_gpu_availability, log_gpu_status
log_gpu_status()
"

# 3. Test full module
python -m screen_guard_service --help

# 4. Test with HF_TOKEN verification
python -c "
import os
from screen_guard_service.service_config import load_runtime_env, setup_environment
from pathlib import Path

env = load_runtime_env(Path.cwd())
setup_environment(env)

print('Environment Setup Complete:')
print(f'  HF_TOKEN: {os.environ.get(\"HF_TOKEN\", \"NOT SET\")[:20]}...')
print(f'  CUDA_VISIBLE_DEVICES: {os.environ.get(\"CUDA_VISIBLE_DEVICES\", \"not set\")}')
"
```

## Next Steps

1. **Configure .env**: Add HF_TOKEN and GPU settings
2. **Verify Setup**: Run GPU detection tests above
3. **Start Monitoring**: `python -m screen_guard_service --mode manual`
4. **Tune Performance**: Adjust scan-interval, min-confidence, focus-profile

## Additional Resources

- [PyTorch GPU Installation](https://pytorch.org/get-started/locally/)
- [HuggingFace Token Guide](https://huggingface.co/docs/hub/security-tokens)
- [NVIDIA CUDA Setup](https://docs.nvidia.com/cuda/cuda-installation-guide-windows/index.html)
- [Apple Metal Performance Shaders](https://developer.apple.com/metal/pytorch/)

## Notes

- First run downloads ML models (~500MB-2GB) - may take 5-10 minutes
- Subsequent runs use cached models (instant startup)
- GPU acceleration improves performance by ~10-50x
- HF_TOKEN is optional but recommended for production use
