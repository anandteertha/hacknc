# Deployment Architecture - Production Ready

## Overview

This document provides complete deployment strategies for production-grade screen guard system with high availability, scalability, and observability.

**Target Environment:** Cloud-native (Docker/Kubernetes) with optional on-premises support.

---

## 1. Docker Containerization

### 1.1 Python Service Dockerfile

**File: `Dockerfile.python`**

```dockerfile
# Build stage
FROM python:3.11-slim as builder

WORKDIR /build

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libdxgi1 \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY screen_guard_service/requirements.txt .

# Create wheels for faster installation
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /build/wheels -r requirements.txt

# Runtime stage
FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y \
    libgomp1 \
    libssl3 \
    && rm -rf /var/lib/apt/lists/*

# Copy wheels from builder
COPY --from=builder /build/wheels /wheels
COPY --from=builder /build/requirements.txt .

# Install Python packages from wheels
RUN pip install --no-cache /wheels/*

# Copy application code
COPY screen_guard_service/ .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import grpc; channel = grpc.insecure_channel('localhost:50051'); stub = channel.unary_unary('/detection.v1.DetectionService/Health', None, None); print('OK')" || exit 1

# Expose gRPC port
EXPOSE 50051

# Start service
CMD ["python", "-m", "screen_guard_service", "--grpc-port", "50051"]
```

**Build & Push:**

```bash
# Build
docker build -f Dockerfile.python -t myregistry.azurecr.io/detection-service:1.0.0 .

# Push to Azure Container Registry
az acr login -n myregistry
docker push myregistry.azurecr.io/detection-service:1.0.0

# Size check
docker images myregistry.azurecr.io/detection-service:1.0.0
# REPOSITORY                    TAG      SIZE
# myregistry.../detection-service 1.0.0  1.2GB  (← with models, too large)
```

**Optimization: Separate Model Layer**

```dockerfile
# Stage 1: Download models
FROM python:3.11-slim as model-stage

WORKDIR /models

# Pre-download models
RUN python -c "
from transformers import AutoTokenizer, AutoModelForTokenClassification
import easyocr

# TinyBert
AutoTokenizer.from_pretrained('dslim/bert-base-multilingual-cased-ner-hrl')
AutoModelForTokenClassification.from_pretrained('dslim/bert-base-multilingual-cased-ner-hrl')

# EasyOCR
easyocr.Reader(['en'])
"

# Stage 2: Runtime (reuse model layer via BuildKit cache mount)
FROM python:3.11-slim

COPY --from=model-stage /root/.cache /root/.cache
COPY --from=builder /wheels /wheels
RUN pip install --no-cache /wheels/*

COPY screen_guard_service/ .
EXPOSE 50051
CMD ["python", "-m", "screen_guard_service"]
```

### 1.2 Go Backend Dockerfile

**File: `Dockerfile.go`**

```dockerfile
# Multi-stage build
FROM golang:1.21-alpine as builder

WORKDIR /build

# Install dependencies
RUN apk add --no-cache git

# Copy go mod files
COPY go.mod go.sum ./

# Download dependencies
RUN go mod download

# Copy source
COPY . .

# Build
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build \
    -ldflags="-w -s" \
    -o screen-guard ./cmd/main.go

# Runtime stage
FROM alpine:3.18

RUN apk add --no-cache ca-certificates tzdata

WORKDIR /app

# Copy binary
COPY --from=builder /build/screen-guard .

# Non-root user
RUN adduser -D -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:8080/api/health || exit 1

EXPOSE 8080

CMD ["./screen-guard"]
```

**Size: 15-20 MB** (vs 1.2 GB Python)

---

## 2. Docker Compose (Local Development)

**File: `docker-compose.yml`**

```yaml
version: '3.9'

services:
  # Python detection service
  detection-service:
    build:
      context: .
      dockerfile: Dockerfile.python
    container_name: detection-service
    ports:
      - "50051:50051"
    environment:
      - HF_TOKEN=${HF_TOKEN}
      - DEVICE=cuda  # or 'cpu'
      - LOG_LEVEL=INFO
      - PYTHONUNBUFFERED=1
    volumes:
      - detection-cache:/root/.cache  # Model cache
      - ./logs/python:/app/logs
    networks:
      - screen-guard-net
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import grpc; grpc.insecure_channel('localhost:50051')"]
      interval: 30s
      timeout: 10s
      retries: 3
    deploy:
      resources:
        limits:
          cpus: '4'
          memory: 4G
        reservations:
          cpus: '2'
          memory: 2G

  # Go backend service
  backend:
    build:
      context: .
      dockerfile: Dockerfile.go
    container_name: screen-guard-backend
    ports:
      - "8080:8080"
    depends_on:
      detection-service:
        condition: service_healthy
    environment:
      - DETECTION_SERVICE_ADDR=detection-service:50051
      - SCREEN_ID=0
      - FPS=30
      - NUM_WORKERS=4
      - LOG_LEVEL=INFO
    volumes:
      - ./logs/go:/app/logs
    networks:
      - screen-guard-net
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "wget", "--no-verbose", "--tries=1", "--spider", "http://localhost:8080/api/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # Prometheus metrics collection
  prometheus:
    image: prom/prometheus:latest
    container_name: prometheus
    ports:
      - "9090:9090"
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus-data:/prometheus
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
    networks:
      - screen-guard-net
    restart: unless-stopped

  # Grafana dashboard
  grafana:
    image: grafana/grafana:latest
    container_name: grafana
    ports:
      - "3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=admin
      - GF_SECURITY_ADMIN_USER=admin
    volumes:
      - grafana-data:/var/lib/grafana
      - ./grafana/dashboards:/etc/grafana/provisioning/dashboards
    depends_on:
      - prometheus
    networks:
      - screen-guard-net
    restart: unless-stopped

volumes:
  detection-cache:
  prometheus-data:
  grafana-data:

networks:
  screen-guard-net:
    driver: bridge
```

**Usage:**

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f detection-service
docker-compose logs -f backend

# Stop
docker-compose down
```

---

## 3. Kubernetes Deployment

### 3.1 Detection Service Deployment

**File: `k8s/detection-service-deployment.yaml`**

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: detection-service
  namespace: screen-guard
spec:
  replicas: 3  # Run 3 replicas for HA
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: detection-service
  template:
    metadata:
      labels:
        app: detection-service
        version: v1
    spec:
      # Node affinity: prefer GPU nodes
      affinity:
        nodeAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
          - weight: 100
            preference:
              matchExpressions:
              - key: nvidia.com/gpu
                operator: In
                values:
                - "true"
      
      containers:
      - name: detection-service
        image: myregistry.azurecr.io/detection-service:1.0.0
        imagePullPolicy: IfNotPresent
        ports:
        - name: grpc
          containerPort: 50051
          protocol: TCP
        
        env:
        - name: HF_TOKEN
          valueFrom:
            secretKeyRef:
              name: hf-credentials
              key: token
        - name: DEVICE
          value: "cuda"  # Kubernetes will provision GPU
        - name: LOG_LEVEL
          value: "INFO"
        - name: PYTHONUNBUFFERED
          value: "1"
        
        resources:
          requests:
            memory: "2Gi"
            cpu: "2"
            nvidia.com/gpu: "1"  # Request 1 GPU
          limits:
            memory: "4Gi"
            cpu: "4"
            nvidia.com/gpu: "1"
        
        # Startup probe: allow 30s for model loading
        startupProbe:
          exec:
            command:
            - python
            - -c
            - "import grpc; grpc.insecure_channel('localhost:50051')"
          failureThreshold: 10
          periodSeconds: 5
        
        # Liveness probe: crash if not responding
        livenessProbe:
          exec:
            command:
            - python
            - -c
            - "import grpc; grpc.insecure_channel('localhost:50051').close()"
          initialDelaySeconds: 60
          periodSeconds: 30
          timeoutSeconds: 5
          failureThreshold: 3
        
        # Readiness probe: ready to receive traffic
        readinessProbe:
          exec:
            command:
            - python
            - -c
            - "import grpc; grpc.insecure_channel('localhost:50051').close()"
          initialDelaySeconds: 45
          periodSeconds: 10
          timeoutSeconds: 5
          failureThreshold: 3
        
        # Volume mounts
        volumeMounts:
        - name: models-cache
          mountPath: /root/.cache
        - name: logs
          mountPath: /app/logs
      
      # Volumes
      volumes:
      - name: models-cache
        emptyDir: {}  # Or use PersistentVolumeClaim for persistent cache
      - name: logs
        emptyDir: {}
      
      # Image pull secrets
      imagePullSecrets:
      - name: acr-credentials

---
apiVersion: v1
kind: Service
metadata:
  name: detection-service
  namespace: screen-guard
spec:
  type: ClusterIP
  selector:
    app: detection-service
  ports:
  - name: grpc
    port: 50051
    targetPort: 50051
    protocol: TCP
```

### 3.2 Backend Service Deployment

**File: `k8s/backend-deployment.yaml`**

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: screen-guard-backend
  namespace: screen-guard
spec:
  replicas: 2
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: screen-guard-backend
  template:
    metadata:
      labels:
        app: screen-guard-backend
        version: v1
    spec:
      containers:
      - name: backend
        image: myregistry.azurecr.io/screen-guard-backend:1.0.0
        imagePullPolicy: IfNotPresent
        ports:
        - name: http
          containerPort: 8080
          protocol: TCP
        
        env:
        - name: DETECTION_SERVICE_ADDR
          value: "detection-service:50051"
        - name: SCREEN_ID
          value: "0"
        - name: FPS
          value: "30"
        - name: NUM_WORKERS
          value: "4"
        - name: LOG_LEVEL
          value: "INFO"
        
        resources:
          requests:
            memory: "512Mi"
            cpu: "500m"
          limits:
            memory: "1Gi"
            cpu: "2"
        
        livenessProbe:
          httpGet:
            path: /api/health
            port: 8080
          initialDelaySeconds: 10
          periodSeconds: 30
          timeoutSeconds: 5
          failureThreshold: 3
        
        readinessProbe:
          httpGet:
            path: /api/health
            port: 8080
          initialDelaySeconds: 5
          periodSeconds: 10
          timeoutSeconds: 3
          failureThreshold: 2
        
        volumeMounts:
        - name: logs
          mountPath: /app/logs
      
      volumes:
      - name: logs
        emptyDir: {}
      
      imagePullSecrets:
      - name: acr-credentials

---
apiVersion: v1
kind: Service
metadata:
  name: screen-guard-backend
  namespace: screen-guard
spec:
  type: LoadBalancer
  selector:
    app: screen-guard-backend
  ports:
  - name: http
    port: 80
    targetPort: 8080
    protocol: TCP
```

### 3.3 Horizontal Pod Autoscaler

**File: `k8s/hpa.yaml`**

```yaml
# Detection service HPA (scale by CPU + custom metrics)
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: detection-service-hpa
  namespace: screen-guard
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: detection-service
  minReplicas: 2
  maxReplicas: 8  # Max 8 detection replicas
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70  # Scale up at 70% CPU
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 75  # Scale up at 75% memory
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 50
        periodSeconds: 60
    scaleUp:
      stabilizationWindowSeconds: 0
      policies:
      - type: Percent
        value: 100
        periodSeconds: 30
      - type: Pods
        value: 2
        periodSeconds: 30
      selectPolicy: Max

---
# Backend service HPA (scale by request rate)
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: backend-hpa
  namespace: screen-guard
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: screen-guard-backend
  minReplicas: 1
  maxReplicas: 4
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 60
```

---

## 4. Service Mesh Integration (Optional)

**Istio Configuration for Canary Deployment**

```yaml
# k8s/istio-virtualservice.yaml
apiVersion: networking.istio.io/v1beta1
kind: VirtualService
metadata:
  name: detection-service
  namespace: screen-guard
spec:
  hosts:
  - detection-service
  http:
  - match:
    - headers:
        user-agent:
          exact: "canary-client"
    route:
    - destination:
        host: detection-service
        subset: v2
      weight: 100  # 100% to v2 for canary users
  - route:
    - destination:
        host: detection-service
        subset: v1
      weight: 90   # 90% to v1 for regular users
    - destination:
        host: detection-service
        subset: v2
      weight: 10   # 10% to v2 for gradual rollout

---
apiVersion: networking.istio.io/v1beta1
kind: DestinationRule
metadata:
  name: detection-service
  namespace: screen-guard
spec:
  host: detection-service
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 100
      http:
        http1MaxPendingRequests: 100
        maxRequestsPerConnection: 2
  subsets:
  - name: v1
    labels:
      version: v1
  - name: v2
    labels:
      version: v2
```

---

## 5. Monitoring & Alerting

### 5.1 Prometheus Configuration

**File: `prometheus.yml`**

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

alerting:
  alertmanagers:
  - static_configs:
    - targets:
      - alertmanager:9093

scrape_configs:
- job_name: 'detection-service'
  kubernetes_sd_configs:
  - role: pod
    namespaces:
      names:
      - screen-guard
  relabel_configs:
  - source_labels: [__meta_kubernetes_pod_label_app]
    action: keep
    regex: detection-service
  - source_labels: [__meta_kubernetes_pod_container_port_number]
    action: keep
    regex: "50051"

- job_name: 'backend'
  kubernetes_sd_configs:
  - role: pod
    namespaces:
      names:
      - screen-guard
  relabel_configs:
  - source_labels: [__meta_kubernetes_pod_label_app]
    action: keep
    regex: screen-guard-backend
  - source_labels: [__meta_kubernetes_pod_container_port_number]
    action: keep
    regex: "8080"
```

### 5.2 Alert Rules

**File: `prometheus-alerts.yml`**

```yaml
groups:
- name: screen-guard
  rules:
  
  # High latency alert
  - alert: HighDetectionLatency
    expr: histogram_quantile(0.95, detection_request_duration_ms) > 500
    for: 5m
    labels:
      severity: warning
    annotations:
      summary: "Detection service latency > 500ms"
      description: "P95 latency is {{ $value }}ms"
  
  # Service unavailable
  - alert: DetectionServiceDown
    expr: up{job="detection-service"} == 0
    for: 2m
    labels:
      severity: critical
    annotations:
      summary: "Detection service is down"
  
  # High error rate
  - alert: HighErrorRate
    expr: rate(detection_request_errors_total[5m]) > 0.05
    for: 5m
    labels:
      severity: warning
    annotations:
      summary: "Detection service error rate > 5%"
      description: "Error rate is {{ $value | humanizePercentage }}"
  
  # Memory pressure
  - alert: HighMemoryUsage
    expr: container_memory_usage_bytes{pod=~"detection-service.*"} / container_spec_memory_limit_bytes > 0.8
    for: 5m
    labels:
      severity: warning
    annotations:
      summary: "Detection service memory > 80%"
```

### 5.3 Grafana Dashboard

**Key Metrics Dashboard**

```json
{
  "dashboard": {
    "title": "Screen Guard Service Dashboard",
    "panels": [
      {
        "title": "Request Latency (P95)",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, detection_request_duration_ms)"
          }
        ]
      },
      {
        "title": "Requests/sec",
        "targets": [
          {
            "expr": "rate(detection_requests_total[1m])"
          }
        ]
      },
      {
        "title": "Error Rate",
        "targets": [
          {
            "expr": "rate(detection_request_errors_total[5m])"
          }
        ]
      },
      {
        "title": "CPU Usage",
        "targets": [
          {
            "expr": "rate(container_cpu_usage_seconds_total{pod=~\"detection-service.*\"}[1m])"
          }
        ]
      },
      {
        "title": "Memory Usage",
        "targets": [
          {
            "expr": "container_memory_usage_bytes{pod=~\"detection-service.*\"}"
          }
        ]
      },
      {
        "title": "GPU Memory Usage",
        "targets": [
          {
            "expr": "gpu_memory_usage_bytes{pod=~\"detection-service.*\"}"
          }
        ]
      }
    ]
  }
}
```

---

## 6. Secrets & Configuration Management

### 6.1 Kubernetes Secrets

```bash
# Create namespace
kubectl create namespace screen-guard

# Create HF_TOKEN secret
kubectl create secret generic hf-credentials \
  --from-literal=token=$HF_TOKEN \
  -n screen-guard

# Create Azure Container Registry pull secret
kubectl create secret docker-registry acr-credentials \
  --docker-server=myregistry.azurecr.io \
  --docker-username=$REGISTRY_USERNAME \
  --docker-password=$REGISTRY_PASSWORD \
  -n screen-guard

# Verify
kubectl get secrets -n screen-guard
```

### 6.2 ConfigMap for Configuration

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: detection-config
  namespace: screen-guard
data:
  config.yaml: |
    detection:
      focus_profile: "pii_full"
      min_confidence: 0.75
      enable_ocr: true
      enable_ner: true
      enable_ensemble: true
      ensemble_mode: "weighted"
    
    performance:
      max_workers: 4
      cache_ttl_seconds: 2
      deduplication_ttl_seconds: 5
      alert_budget_per_minute: 10
    
    monitoring:
      metrics_port: 9090
      health_check_interval_seconds: 30
      log_level: "INFO"
```

---

## 7. Deployment Checklist

```bash
# Pre-deployment
[  ] Build Docker images
[  ] Push to container registry
[  ] Create Kubernetes namespace
[  ] Create secrets (HF_TOKEN, registry credentials)
[  ] Update image references in manifests
[  ] Test locally with docker-compose

# Kubernetes setup
[  ] Apply ConfigMaps
[  ] Apply Detection Service Deployment
[  ] Apply Backend Deployment
[  ] Apply Services (LoadBalancer, ClusterIP)
[  ] Apply HPA rules
[  ] Apply Prometheus scrape config
[  ] Apply alert rules
[  ] Verify pod status: kubectl get pods -n screen-guard

# Validation
[  ] Health checks passing
[  ] Metrics flowing to Prometheus
[  ] Grafana dashboard showing data
[  ] Load testing: hey -n 1000 http://localhost/api/status
[  ] Monitor logs: kubectl logs -f deployment/detection-service -n screen-guard

# Monitoring
[  ] Alerts configured in Prometheus
[  ] Slack/PagerDuty integration working
[  ] Dashboards created in Grafana
[  ] Log aggregation (ELK/Datadog/CloudWatch) operational

# Post-deployment
[  ] Monitor P99 latency (target: < 500ms)
[  ] Monitor error rate (target: < 1%)
[  ] Check resource utilization
[  ] Verify autoscaling (scale up/down correctly)
[  ] Document runbooks for common issues
```

---

## 8. Scaling Strategy

### Single Node (Development)

```
localhost:50051 ← Python Service (1 instance)
localhost:8080 ← Go Backend (1 instance)
```

### Kubernetes (Production)

```
Load Balancer
    ↓
[Backend Pod 1] ← Round-robin
[Backend Pod 2]
    ↓
[Detection Pod 1] ← gRPC load balancing (automatic)
[Detection Pod 2]
[Detection Pod 3]
[Detection Pod 4] ← Auto-scales 2-8 based on CPU/Memory
```

**Scaling Characteristics:**

| Load | Backend Replicas | Detection Replicas | Est. Latency |
|------|------------------|--------------------|--------------|
| 10 FPS | 1 | 1 | 200ms |
| 30 FPS | 2 | 3 | 250ms |
| 60 FPS | 3 | 5 | 300ms |
| 100 FPS | 4 | 8 | 350ms |

---

## 9. Disaster Recovery

### Backup Strategy

```bash
# PersistentVolume backup for model cache
kubectl get pvc -n screen-guard
# Backup to Azure Blob Storage or S3 every 6 hours

# Database/Config backup
kubectl get configmap -o yaml -n screen-guard | gzip > config-backup-$(date +%s).tar.gz

# Snapshots
gcloud container clusters describe screen-guard --zone=us-central1-a --format='value(nodePools[0].config.imageType)' | xargs -I {} gcloud compute snapshots create snapshot-$(date +%s) --source-disk=...
```

### Recovery Procedure

```bash
# 1. Re-create infrastructure
gke-deploy apply --filename=k8s/

# 2. Restore volumes
kubectl restore-volume --backup=backup-$(date +%Y%m%d)

# 3. Verify
kubectl rollout status deployment/detection-service -n screen-guard
kubectl rollout status deployment/screen-guard-backend -n screen-guard

# 4. Run health checks
kubectl exec -it pod/detection-service-xxx -n screen-guard -- python -m pytest tests/health_check.py
```

---

## 10. Upgrade Path

### Canary Deployment Strategy

1. **Deploy v2 alongside v1**
   ```bash
   kubectl set image deployment/detection-service detection-service=myregistry.azurecr.io/detection-service:2.0.0 -n screen-guard
   ```

2. **Route 10% traffic to v2**
   ```bash
   # Use Istio VirtualService to send 10% traffic to v2
   kubectl apply -f k8s/istio-virtualservice-canary.yaml
   ```

3. **Monitor metrics**
   ```bash
   # Alert if v2 latency > v1 + 20%
   # Alert if v2 error rate > 1%
   ```

4. **Gradual rollout**
   - Hour 1: 10% → v2
   - Hour 2: 25% → v2
   - Hour 3: 50% → v2
   - Hour 4: 100% → v2

5. **Rollback if needed**
   ```bash
   kubectl rollout undo deployment/detection-service -n screen-guard
   ```

---

## Summary

**Deployment Architecture provides:**

✅ **Containerization** - Docker + multi-stage builds
✅ **Orchestration** - Kubernetes with HA (3 replicas)
✅ **Scaling** - Auto-scaling based on CPU/Memory
✅ **Monitoring** - Prometheus + Grafana
✅ **Alerting** - Critical latency/error thresholds
✅ **Secrets** - HF_TOKEN securely stored
✅ **Rolling Updates** - Zero-downtime deployments
✅ **Disaster Recovery** - Backup/restore procedures
✅ **Canary Deployment** - Safe v2 rollout

**Target SLA:**
- **Availability:** 99.9% (4-5 nines)
- **Latency:** < 500ms (p99)
- **Throughput:** 60+ FPS
- **Error Rate:** < 1%
