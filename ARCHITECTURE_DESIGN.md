# Screen Guard Service - Production Architecture Design

## Executive Summary

This document defines a production-grade, enterprise-ready architecture for real-time sensitive data detection in screen sharing. The system separates concerns into:
- **Python Service**: ML inference engine (models, detection, scoring)
- **Go Backend**: Orchestration, API, alerts, business logic
- **Communication**: gRPC + protobuf for high-performance RPC

**Performance Targets:**
- Frame detection latency: < 500ms (p99)
- Alert delivery: < 1s
- System throughput: 30+ FPS on CPU, 60+ FPS on GPU
- Model load time: < 5s
- No Python startup overhead per detection

---

## Architecture Design

### 1. System Boundaries

```
┌─────────────────────────────────────────────────────────────────┐
│                     Go Application Server                        │
├─────────────────────────────────────────────────────────────────┤
│  • REST API (Config, Status, Alerts)                            │
│  • Screen Capture Orchestration                                 │
│  • Frame Queue Management                                       │
│  • Alert Pipeline & Notification                                │
│  • Metrics & Monitoring                                         │
└─────────────────────────────────────────────────────────────────┘
              │
              │ gRPC (Binary Streaming)
              │ << 10ms latency >>
              │
┌─────────────────────────────────────────────────────────────────┐
│              Python ML Detection Service                         │
├─────────────────────────────────────────────────────────────────┤
│  • Transformers, BART, NER Models (Loaded at Startup)           │
│  • EasyOCR Engine                                               │
│  • Regex Pattern Engine                                          │
│  • Confidence Fusion                                             │
│  • GPU Acceleration Support                                      │
└─────────────────────────────────────────────────────────────────┘
```

### 2. Service Responsibilities

**Go Backend (`screen_guard` service):**
- REST API for configuration and control
- Screen capture orchestration
- Frame routing to Python service
- Detection result aggregation
- Alert generation and delivery
- Audit logging
- Health monitoring

**Python Service (`detection_service`):**
- Initialize ML models once at startup
- Process frames on demand
- Return structured detection results
- Support real-time frame streaming
- Report service health
- No business logic - purely detection

### 3. Communication Protocol: gRPC + Protobuf

**Why gRPC:**
- Binary serialization (3-5x faster than JSON)
- HTTP/2 multiplexing (parallel requests on single connection)
- Streaming support (efficient frame batching)
- Connection pooling (no connection overhead)
- Language agnostic
- Built-in retry and timeout
- 10-20ms roundtrip latency vs 50-100ms with REST

**Protocol Definition:**
```protobuf
syntax = "proto3";

package detection;

service DetectionService {
  rpc Detect(DetectionRequest) returns (DetectionResponse);
  rpc Health(HealthCheckRequest) returns (HealthCheckResponse);
  rpc StreamDetect(stream DetectionRequest) returns (stream DetectionResponse);
}

message Frame {
  bytes data = 1;           // JPEG/PNG encoded
  int64 timestamp = 2;      // milliseconds since epoch
  string frame_id = 3;      // unique frame identifier
  int32 width = 4;
  int32 height = 5;
}

message DetectionRequest {
  Frame frame = 1;
  DetectionConfig config = 2;
}

message Detection {
  string rule_name = 1;     // credit_card, ssn, api_key, etc.
  string category = 2;      // sensitive, financial, credential, etc.
  string severity = 3;      // CRITICAL, HIGH, MEDIUM, LOW
  float confidence = 4;     // 0.0 - 1.0
  string matched_text = 5;  // masked for security
  string detection_method = 6; // regex, ner, contextual, ensemble
  BoundingBox bbox = 7;     // location on image
  string context = 8;       // surrounding text
}

message BoundingBox {
  int32 x1 = 1;
  int32 y1 = 2;
  int32 x2 = 3;
  int32 y2 = 4;
  float confidence = 5;
}

message DetectionResponse {
  string frame_id = 1;
  int64 timestamp = 2;
  repeated Detection detections = 3;
  float risk_score = 4;     // 0.0 - 1.0
  int32 processing_ms = 5;  // inference time
  bool has_critical = 6;    // fast-track alert decision
}

message DetectionConfig {
  string focus_profile = 1; // pii_core, pii_full, all
  float min_confidence = 2; // detection threshold
  bool enable_ocr = 3;
  bool enable_ner = 4;
  bool enable_ensemble = 5;
}

message HealthCheckRequest {}

message HealthCheckResponse {
  string status = 1;        // UP, DOWN, DEGRADED
  string version = 2;
  int64 uptime_ms = 3;
  int32 models_loaded = 4;
  float gpu_available = 5;  // 1.0 if available, 0.0 if not
}
```

### 4. Data Flow

```
┌─────────────────────────────────────────────────────────────┐
│ 1. SCREEN CAPTURE (Go)                                      │
│    Capture 30 FPS @ 1920x1080                               │
└─────────────────────────────────────────────────────────────┘
                        │
                        │ Frame Stream (gRPC)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. DETECTION (Python)                                       │
│    - OCR: Extract text (parallel GPU)                       │
│    - NER: Entity recognition                                │
│    - Scoring: Confidence fusion                             │
│    - Returns: Detections + Risk Score + Bboxes             │
│    Latency: 100-300ms (GPU), 300-500ms (CPU)               │
└─────────────────────────────────────────────────────────────┘
                        │
                        │ Detection Results (gRPC)
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. AGGREGATION (Go)                                         │
│    - Deduplicate detections (same ROI < 1s)                │
│    - Temporal correlation (memory of last 5s)              │
│    - Confidence elevation (multiple frames raise threshold) │
└─────────────────────────────────────────────────────────────┘
                        │
                        │ Aggregated Detections
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. ALERT DECISION (Go)                                      │
│    - Risk score calculation                                 │
│    - Throttling (no alert spam)                             │
│    - Escalation (repeated detections = higher severity)     │
└─────────────────────────────────────────────────────────────┘
                        │
                        │ Alerts
                        ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. NOTIFICATION (Go)                                        │
│    - Webhook                                                │
│    - Event stream                                           │
│    - Database logging                                       │
│    - Dashboard update                                       │
└─────────────────────────────────────────────────────────────┘
```

### 5. Concurrency Model

**Python Service:**
```
┌──────────────────┐
│ gRPC Server (N workers, thread pool)
├──────────────────┤
│ Async I/O (frame receiving)
│ Sync Processing (model inference)
│ GPU device management
│ Result serialization
└──────────────────┘
```

**Go Application:**
```
┌──────────────────────────────────────────────────────┐
│ Goroutines (lightweight threads)
├──────────────────────────────────────────────────────┤
│ Screen Capture: 1 routine @ 30 FPS
│ Frame Buffering: 1 routine (queue manager)
│ Detection: N worker pool (async gRPC calls)
│ Alert Processing: 1 routine (deduplication)
│ HTTP API: Standard server (non-blocking)
│ Monitoring: 1 routine (metrics collection)
└──────────────────────────────────────────────────────┘
```

### 6. Latency Optimization Strategy

**Minimize Python Startup Overhead:**
1. ✅ Load models ONCE at service startup (5-10s)
2. ✅ Keep connection persistent (gRPC connection pooling)
3. ✅ Use binary protocol (protobuf vs JSON)
4. ✅ Batch frames for amortized cost

**Efficient Frame Handling:**
1. ✅ Compress frames (JPEG quality 85 = ~50KB per 1920x1080)
2. ✅ Skip duplicate frames (hash-based dedup)
3. ✅ Downscale if needed (1920x1080 → 1280x720)
4. ✅ Stream frames continuously (don't wait for response)

**Model Optimization:**
1. ✅ Use quantized models (int8 = 4x faster, minimal accuracy loss)
2. ✅ GPU acceleration (10-50x faster inference)
3. ✅ Batch inference (process 5-10 frames at once)
4. ✅ Cache model outputs for identical frames

**Connection & Network:**
1. ✅ HTTP/2 multiplexing (single persistent connection)
2. ✅ Connection pooling (3-5 connections)
3. ✅ Async/await (non-blocking calls)
4. ✅ Request timeouts (500ms max wait per frame)

### 7. Frame Batching & Streaming

**Strategy 1: Streaming (Recommended for 30+ FPS)**
```
Go sends continuous frame stream:
Frame 1 (t=0ms) ─────────┐
Frame 2 (t=33ms) ────────┼──→ Python gRPC Stream
Frame 3 (t=66ms) ────────┼    (non-blocking)
Frame 4 (t=100ms) ───────┤
...                       │
                          ▼
Python detects as stream flows:
Detection 1 (t=30ms) ─────┐
Detection 2 (t=63ms) ─────┼──→ Go Alert Pipeline
Detection 3 (t=96ms) ─────┤
Detection 4 (t=129ms) ────┘

Total latency: Frame capture + 100-300ms detection + 50ms alert = ~400-500ms
```

**Strategy 2: Batching (Fallback for < 15 FPS)**
```
Buffer 5 frames:
Frames 1-5 → Send batch → Detect all 5 → Get 5 responses

Better for CPU-only systems where detection is slow enough that buffering helps
```

---

## Performance Targets & Justification

| Metric | Target | How Achieved |
|--------|--------|-------------|
| Frame Detection Latency (p99) | < 500ms | Streaming + GPU + binary protocol |
| Alert Delivery | < 1000ms | Direct notification pipeline |
| System Throughput | 30+ FPS (CPU) | Parallel processing |
| System Throughput | 60+ FPS (GPU) | Quantized models + batch |
| Model Startup | < 5s | Pre-load at service init |
| Per-Frame RPC | 10-20ms | gRPC + protobuf |
| Detection Processing | 100-300ms | Depends on GPU/model size |
| Python Restart Overhead | 0ms | Long-running service |

---

## Summary of Design Principles

1. **Separation of Concerns**: Go handles orchestration, Python handles inference only
2. **Long-Running Services**: Both Go and Python run continuously, avoiding startup overhead
3. **Async Communication**: Streaming where possible, batching as fallback
4. **Low-Latency Network**: gRPC/protobuf chosen over REST/JSON
5. **GPU Support**: First-class support, with CPU fallback
6. **Production Ready**: Health checks, monitoring, structured logging
7. **Scalability**: Easy to add Python service replicas behind load balancer
8. **Enterprise Ready**: Audit logging, configurable detection, real-time control

---

## Next Steps

See:
- `PYTHON_SERVICE_DESIGN.md` - Detailed Python service implementation
- `GO_INTEGRATION_DESIGN.md` - Detailed Go backend design
- `DATA_CONTRACT.md` - Complete protobuf definitions
- `PERFORMANCE_TUNING.md` - Optimization guide
- `DEPLOYMENT_GUIDE.md` - Production deployment model
