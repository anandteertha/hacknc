# Data Contract - Protocol Buffer Definitions

## Overview

This document defines the gRPC service interface and protobuf message structures for communication between the Go backend and Python detection engine.

**File: `proto/detection/v1/detection.proto`**

---

## 1. Protobuf Service Definition

```protobuf
syntax = "proto3";

package detection.v1;

option go_package = "github.com/yourusername/screen-guard/proto/detection/v1;detectionv1";
option python_package = "detection.v1";

import "google/protobuf/timestamp.proto";

service DetectionService {
  // Single-frame detection (request-response)
  rpc Detect(DetectionRequest) returns (DetectionResponse) {}
  
  // Streaming detection for continuous frame feed
  rpc StreamDetect(stream DetectionStreamRequest) returns (stream DetectionStreamResponse) {}
  
  // Health check endpoint
  rpc Health(HealthCheckRequest) returns (HealthCheckResponse) {}
}
```

---

## 2. Core Message Types

### Frame Message

```protobuf
message Frame {
  // Unique frame identifier (e.g., "f_12345")
  string frame_id = 1;
  
  // JPEG-encoded image data (~50KB for 1920x1080)
  bytes data = 2;
  
  // Unix timestamp in milliseconds when captured
  int64 timestamp = 3;
  
  // Image dimensions
  int32 width = 4;
  int32 height = 5;
  
  // Optional: Source identifier (screen 0, 1, etc.)
  int32 screen_id = 6;
  
  // Optional: Encoding hint ("jpeg", "png", "bgr")
  string encoding = 7;
}
```

**Size Calculation:**
- 1920x1080 @ JPEG quality 85: ~50-70 KB
- Transport overhead (gRPC headers): ~1-2 KB
- **Total per frame: ~60-75 KB**
- At 30 FPS: ~2 MB/s network bandwidth

### Detection Configuration

```protobuf
enum FocusProfile {
  FOCUS_PROFILE_UNSPECIFIED = 0;
  FOCUS_PROFILE_PII_FULL = 1;        // All PII types
  FOCUS_PROFILE_CREDENTIALS = 2;      // Passwords, API keys, tokens
  FOCUS_PROFILE_PII_LIGHT = 3;        // Names, emails, phone only
  FOCUS_PROFILE_SECRETS_ONLY = 4;     // Crypto keys, auth tokens
}

message DetectionConfig {
  // Which profile to run
  FocusProfile focus_profile = 1;
  
  // Confidence threshold (0.0-1.0)
  float min_confidence = 2;
  
  // Feature flags
  bool enable_ocr = 3;
  bool enable_ner = 4;
  bool enable_regex = 5;
  bool enable_ensemble = 6;
  
  // Ensemble type
  enum EnsembleMode {
    MODE_UNSPECIFIED = 0;
    MODE_VOTING = 1;       // All 3 methods must agree
    MODE_WEIGHTED = 2;     // Weighted confidence fusion
    MODE_SOFT_VOTING = 3;  // Any 2 of 3 methods
  }
  EnsembleMode ensemble_mode = 7;
  
  // Optional: Custom regex patterns
  repeated string custom_patterns = 8;
  
  // Timeout in milliseconds
  int32 timeout_ms = 9;
}
```

### Detection Types

```protobuf
enum DetectionType {
  TYPE_UNSPECIFIED = 0;
  TYPE_CREDIT_CARD = 1;
  TYPE_SSN = 2;
  TYPE_PHONE = 3;
  TYPE_EMAIL = 4;
  TYPE_PASSWORD = 5;
  TYPE_API_KEY = 6;
  TYPE_JWT_TOKEN = 7;
  TYPE_PRIVATE_KEY = 8;
  TYPE_DATABASE_URL = 9;
  TYPE_AWS_KEY = 10;
  TYPE_PERSON_NAME = 11;
  TYPE_ORGANIZATION = 12;
  TYPE_LOCATION = 13;
  TYPE_MONETARY_VALUE = 14;
}
```

### Detection Message

```protobuf
message Detection {
  // Detection identifier
  string detection_id = 1;
  
  // What was detected
  DetectionType type = 2;
  
  // Text that was detected
  string matched_text = 3;
  
  // Display text (redacted if needed)
  string display_text = 4;
  
  // Confidence score (0.0-1.0)
  float confidence = 5;
  
  // Bounding box if OCR-based
  message BoundingBox {
    float x = 1;      // Normalized 0-1
    float y = 2;
    float width = 3;
    float height = 4;
  }
  BoundingBox bounding_box = 6;
  
  // Detection source
  enum Source {
    SOURCE_UNSPECIFIED = 0;
    SOURCE_OCR = 1;        // EasyOCR text extraction
    SOURCE_NER = 2;        // Named Entity Recognition
    SOURCE_REGEX = 3;      // Regex pattern matching
  }
  Source source = 7;
  
  // Severity level
  enum Severity {
    SEVERITY_UNSPECIFIED = 0;
    SEVERITY_INFO = 1;
    SEVERITY_LOW = 2;
    SEVERITY_MEDIUM = 3;
    SEVERITY_HIGH = 4;
    SEVERITY_CRITICAL = 5;
  }
  Severity severity = 8;
}
```

### Detection Response

```protobuf
message DetectionResponse {
  // Request identifier for tracking
  string frame_id = 1;
  
  // All detected items
  repeated Detection detections = 2;
  
  // Overall risk assessment
  float risk_score = 3;  // 0.0 (safe) to 1.0 (critical)
  
  // True if any CRITICAL severity detection
  bool has_critical = 4;
  
  // True if any HIGH severity detection
  bool has_high = 5;
  
  // Counts by type
  message DetectionStats {
    int32 total_detections = 1;
    int32 critical_count = 2;
    int32 high_count = 3;
    map<string, int32> by_type = 4;  // "credit_card" -> 2
  }
  DetectionStats stats = 6;
  
  // Processing metadata
  message Metadata {
    int64 frame_timestamp = 1;
    int64 response_timestamp = 2;
    int32 processing_time_ms = 3;
    string device_used = 4;  // "cuda:0" or "cpu"
    string model_version = 5;
  }
  Metadata metadata = 7;
}
```

---

## 3. Streaming Request/Response

### Stream Request

```protobuf
message DetectionStreamRequest {
  oneof payload {
    Frame frame = 1;
    DetectionConfig config = 2;
    StreamControl control = 3;
  }
}

message StreamControl {
  enum Command {
    COMMAND_UNSPECIFIED = 0;
    COMMAND_PAUSE = 1;
    COMMAND_RESUME = 2;
    COMMAND_CLOSE = 3;
  }
  Command command = 1;
}
```

### Stream Response

```protobuf
message DetectionStreamResponse {
  oneof payload {
    DetectionResponse detection_result = 1;
    StreamStatus status = 2;
    StreamError error = 3;
  }
}

message StreamStatus {
  enum State {
    STATE_UNSPECIFIED = 0;
    STATE_READY = 1;
    STATE_PROCESSING = 2;
    STATE_PAUSED = 3;
  }
  State state = 1;
  int32 frames_received = 2;
  int32 frames_processed = 3;
  int32 queue_depth = 4;
}

message StreamError {
  string error_code = 1;
  string error_message = 2;
  int32 frame_id = 3;
}
```

---

## 4. Health Check

```protobuf
message HealthCheckRequest {
  string service = 1;  // Optional service name
}

message HealthCheckResponse {
  enum ServingStatus {
    SERVING_STATUS_UNSPECIFIED = 0;
    SERVING = 1;
    NOT_SERVING = 2;
    UNKNOWN = 3;
  }
  ServingStatus status = 1;
  
  // System status
  message SystemMetrics {
    string device = 1;           // "cuda:0" or "cpu"
    float gpu_memory_usage_mb = 2;
    float cpu_usage_percent = 3;
    int32 pending_requests = 4;
    string model_version = 5;
  }
  SystemMetrics metrics = 2;
  
  // Timestamp
  int64 timestamp = 3;
}
```

---

## 5. Request/Response Messages

### Single Detection Request

```protobuf
message DetectionRequest {
  string request_id = 1;
  Frame frame = 2;
  DetectionConfig config = 3;
}
```

---

## 6. Generated Code Location

### Python Generation

```bash
# Install protoc compiler and plugins
pip install grpcio grpcio-tools

# Generate Python gRPC code
python -m grpc_tools.protoc \
  -I./proto \
  --python_out=./ \
  --grpc_python_out=./ \
  proto/detection/v1/detection.proto

# Output files:
# - proto/detection/v1/detection_pb2.py (messages)
# - proto/detection/v1/detection_pb2_grpc.py (service stubs)
```

### Go Generation

```bash
# Install protoc compiler and Go plugins
go install github.com/grpc/grpc-go/cmd/protoc-gen-go-grpc@latest
go install google.golang.org/protobuf/cmd/protoc-gen-go@latest

# Generate Go gRPC code
protoc \
  --go_out=. --go_opt=paths=source_relative \
  --go-grpc_out=. --go-grpc_opt=paths=source_relative \
  proto/detection/v1/detection.proto

# Output files:
# - proto/detection/v1/detection.pb.go (messages)
# - proto/detection/v1/detection_grpc.pb.go (service stubs)
```

---

## 7. Python Service Implementation

### Server-side (Python)

```python
# detect_service.py
import grpc
from detection.v1 import detection_pb2, detection_pb2_grpc
from detection_engine import DetectionEngine

class DetectionServicer(detection_pb2_grpc.DetectionServiceServicer):
    
    def __init__(self, config):
        self.engine = DetectionEngine(config)
    
    def Detect(self, request, context):
        """Single-frame detection"""
        try:
            # Decode frame
            frame_data = request.frame.data
            width = request.frame.width
            height = request.frame.height
            
            # Run detection
            detections, risk_score = self.engine.detect_sensitive_content(
                frame_data, width, height, request.config
            )
            
            # Build response
            response = detection_pb2.DetectionResponse(
                frame_id=request.frame.frame_id,
                detections=detections,
                risk_score=risk_score,
                has_critical=risk_score > 0.9,
                has_high=risk_score > 0.7,
            )
            
            return response
            
        except Exception as e:
            context.set_details(f"Detection failed: {str(e)}")
            context.set_code(grpc.StatusCode.INTERNAL)
            return detection_pb2.DetectionResponse()
    
    def StreamDetect(self, request_iterator, context):
        """Streaming detection for continuous frames"""
        for request in request_iterator:
            if request.HasField("frame"):
                # Process frame
                response = self.Detect(
                    detection_pb2.DetectionRequest(
                        frame=request.frame,
                        config=request.config
                    ),
                    context
                )
                
                # Stream response back
                yield response
                
            elif request.HasField("config"):
                # Config update
                self.engine.update_config(request.config)
                
            elif request.HasField("control"):
                # Handle control (pause, resume, close)
                if request.control.command == detection_pb2.StreamControl.COMMAND_CLOSE:
                    break
    
    def Health(self, request, context):
        """Health check"""
        return detection_pb2.HealthCheckResponse(
            status=detection_pb2.HealthCheckResponse.SERVING,
            metrics=detection_pb2.HealthCheckResponse.SystemMetrics(
                device=self.engine.device,
                gpu_memory_usage_mb=self.engine.get_gpu_memory(),
                model_version=self.engine.version,
            )
        )
```

### Client-side (Go)

```go
// client usage in Go
ctx, cancel := context.WithTimeout(context.Background(), 500*time.Millisecond)
defer cancel()

// Single detection
resp, err := client.Detect(ctx, &detection_pb2.DetectionRequest{
    RequestId: "req_001",
    Frame: &detection_pb2.Frame{
        FrameId: "f_123",
        Data:    jpegData,
        Width:   1920,
        Height:  1080,
    },
    Config: &detection_pb2.DetectionConfig{
        FocusProfile: detection_pb2.FocusProfile_FOCUS_PROFILE_PII_FULL,
        MinConfidence: 0.75,
        EnableOcr: true,
        EnableNer: true,
        EnsembleMode: detection_pb2.DetectionConfig_MODE_WEIGHTED,
    },
})

// Check response
if resp.HasCritical {
    log.Printf("CRITICAL: %d detections found", len(resp.Detections))
}
```

---

## 8. Backward Compatibility

Proto versioning strategy:

```protobuf
// v2 (future)
service DetectionService {
  rpc Detect(DetectionRequest) returns (DetectionResponse) {}
  rpc StreamDetect(stream DetectionStreamRequest) returns (stream DetectionStreamResponse) {}
  rpc Health(HealthCheckRequest) returns (HealthCheckResponse) {}
  
  // NEW in v2
  rpc BatchDetect(BatchDetectionRequest) returns (BatchDetectionResponse) {}
}
```

**Rules:**
- ✅ Add new fields at end (safe)
- ✅ Add new methods (new version)
- ✅ Add new message types (safe)
- ❌ Remove fields (breaking)
- ❌ Rename fields (breaking)
- ❌ Change field numbers (breaking)

---

## 9. Size Benchmarks

| Component | Size |
|-----------|------|
| Frame message (1920x1080) | 50-75 KB |
| DetectionRequest | 51-80 KB |
| Single Detection | 200-400 bytes |
| DetectionResponse (10 detections) | ~5 KB |
| **RPC overhead (headers)** | ~1-2 KB |
| **Total per request** | ~55-85 KB |

**Network Performance:**
- Gigabit Ethernet: ~85 KB in ~7ms
- Total latency: 7ms network + 100-300ms processing = 107-307ms

---

## 10. Actual .proto File

Save as `scanner/hacknc/proto/detection/v1/detection.proto`:

```protobuf
syntax = "proto3";

package detection.v1;

option go_package = "github.com/yourusername/screen-guard/proto/detection/v1;detectionv1";
option python_package = "detection.v1";

service DetectionService {
  rpc Detect(DetectionRequest) returns (DetectionResponse) {}
  rpc StreamDetect(stream DetectionStreamRequest) returns (stream DetectionStreamResponse) {}
  rpc Health(HealthCheckRequest) returns (HealthCheckResponse) {}
}

enum FocusProfile {
  FOCUS_PROFILE_UNSPECIFIED = 0;
  FOCUS_PROFILE_PII_FULL = 1;
  FOCUS_PROFILE_CREDENTIALS = 2;
  FOCUS_PROFILE_PII_LIGHT = 3;
  FOCUS_PROFILE_SECRETS_ONLY = 4;
}

message DetectionConfig {
  FocusProfile focus_profile = 1;
  float min_confidence = 2;
  bool enable_ocr = 3;
  bool enable_ner = 4;
  bool enable_regex = 5;
  bool enable_ensemble = 6;
  enum EnsembleMode {
    MODE_UNSPECIFIED = 0;
    MODE_VOTING = 1;
    MODE_WEIGHTED = 2;
    MODE_SOFT_VOTING = 3;
  }
  EnsembleMode ensemble_mode = 7;
  repeated string custom_patterns = 8;
  int32 timeout_ms = 9;
}

enum DetectionType {
  TYPE_UNSPECIFIED = 0;
  TYPE_CREDIT_CARD = 1;
  TYPE_SSN = 2;
  TYPE_PHONE = 3;
  TYPE_EMAIL = 4;
  TYPE_PASSWORD = 5;
  TYPE_API_KEY = 6;
  TYPE_JWT_TOKEN = 7;
  TYPE_PRIVATE_KEY = 8;
  TYPE_DATABASE_URL = 9;
  TYPE_AWS_KEY = 10;
  TYPE_PERSON_NAME = 11;
  TYPE_ORGANIZATION = 12;
  TYPE_LOCATION = 13;
  TYPE_MONETARY_VALUE = 14;
}

message Frame {
  string frame_id = 1;
  bytes data = 2;
  int64 timestamp = 3;
  int32 width = 4;
  int32 height = 5;
  int32 screen_id = 6;
  string encoding = 7;
}

message Detection {
  string detection_id = 1;
  DetectionType type = 2;
  string matched_text = 3;
  string display_text = 4;
  float confidence = 5;
  message BoundingBox {
    float x = 1;
    float y = 2;
    float width = 3;
    float height = 4;
  }
  BoundingBox bounding_box = 6;
  enum Source {
    SOURCE_UNSPECIFIED = 0;
    SOURCE_OCR = 1;
    SOURCE_NER = 2;
    SOURCE_REGEX = 3;
  }
  Source source = 7;
  enum Severity {
    SEVERITY_UNSPECIFIED = 0;
    SEVERITY_INFO = 1;
    SEVERITY_LOW = 2;
    SEVERITY_MEDIUM = 3;
    SEVERITY_HIGH = 4;
    SEVERITY_CRITICAL = 5;
  }
  Severity severity = 8;
}

message DetectionResponse {
  string frame_id = 1;
  repeated Detection detections = 2;
  float risk_score = 3;
  bool has_critical = 4;
  bool has_high = 5;
  message DetectionStats {
    int32 total_detections = 1;
    int32 critical_count = 2;
    int32 high_count = 3;
    map<string, int32> by_type = 4;
  }
  DetectionStats stats = 6;
  message Metadata {
    int64 frame_timestamp = 1;
    int64 response_timestamp = 2;
    int32 processing_time_ms = 3;
    string device_used = 4;
    string model_version = 5;
  }
  Metadata metadata = 7;
}

message DetectionRequest {
  string request_id = 1;
  Frame frame = 2;
  DetectionConfig config = 3;
}

message DetectionStreamRequest {
  oneof payload {
    Frame frame = 1;
    DetectionConfig config = 2;
    StreamControl control = 3;
  }
}

message StreamControl {
  enum Command {
    COMMAND_UNSPECIFIED = 0;
    COMMAND_PAUSE = 1;
    COMMAND_RESUME = 2;
    COMMAND_CLOSE = 3;
  }
  Command command = 1;
}

message DetectionStreamResponse {
  oneof payload {
    DetectionResponse detection_result = 1;
    StreamStatus status = 2;
    StreamError error = 3;
  }
}

message StreamStatus {
  enum State {
    STATE_UNSPECIFIED = 0;
    STATE_READY = 1;
    STATE_PROCESSING = 2;
    STATE_PAUSED = 3;
  }
  State state = 1;
  int32 frames_received = 2;
  int32 frames_processed = 3;
  int32 queue_depth = 4;
}

message StreamError {
  string error_code = 1;
  string error_message = 2;
  int32 frame_id = 3;
}

message HealthCheckRequest {
  string service = 1;
}

message HealthCheckResponse {
  enum ServingStatus {
    SERVING_STATUS_UNSPECIFIED = 0;
    SERVING = 1;
    NOT_SERVING = 2;
    UNKNOWN = 3;
  }
  ServingStatus status = 1;
  message SystemMetrics {
    string device = 1;
    float gpu_memory_usage_mb = 2;
    float cpu_usage_percent = 3;
    int32 pending_requests = 4;
    string model_version = 5;
  }
  SystemMetrics metrics = 2;
  int64 timestamp = 3;
}
```

---

## Summary

✅ **Protocol Benefits:**
- Binary serialization (50% smaller than JSON)
- Type-safe contracts
- Code generation (Go + Python)
- Backward compatible (new fields optional)
- Streaming support for real-time processing
- Well-defined errors and health checks

✅ **Next Steps:**
1. Save .proto file
2. Run protoc code generation
3. Update Python gRPC server with generated stubs
4. Update Go client with generated stubs
5. Integration testing with end-to-end flow
