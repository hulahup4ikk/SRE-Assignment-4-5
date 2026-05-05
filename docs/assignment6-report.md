# Assignment 6: Automation in SRE and Capacity Planning

## Objective

This assignment extends the existing microservices platform from the earlier incident response and Terraform work with operational automation, monitoring-based alerting, and capacity-planning support.

The implementation in this repository focuses on:

- automated recovery through Docker restart policies
- standardized health checks across the gateway and services
- pre-deployment configuration validation
- monitoring for downtime, latency, error rate, CPU usage, memory usage, and database connectivity
- reproducible load generation for observing system behavior under stress

## Implemented Changes

### 1. Docker Automation

The runtime stack in `docker-compose.yml` was updated to include:

- `restart: unless-stopped` on application, database, and monitoring containers
- health-check start periods to reduce false negatives during startup
- an Nginx health check so the public gateway participates in the same recovery workflow
- parameterized CPU and memory limits for each service using `.env`

These changes reduce manual intervention after transient failures and make the runtime more predictable during load testing.

### 2. Configuration Standardization

Tracked templates were added for repeatable deployment:

- `.env.example`
- `terraform/terraform.tfvars.example`

The script `scripts/validate-config.ps1` validates the runtime configuration before deployment by:

- checking required `.env` variables
- ensuring the incident database port is not still active
- verifying tracked config templates are present
- running `docker compose config --quiet`

This directly addresses the type of misconfiguration that caused the Assignment 4 incident.

### 3. Monitoring and Alerting

Prometheus alert coverage was expanded in `monitoring/prometheus/alerts.yml`.

Implemented alerts:

- `MicroserviceTargetDown`
- `ContainerMetricsExporterDown`
- `OrderServiceDatabaseDisconnected`
- `OrderServiceDatabaseErrors`
- `MicroserviceHighErrorRate`
- `MicroserviceHighLatencyP95`
- `MicroserviceHighCPUUsage`
- `MicroserviceHighMemoryUsage`
- `ContainerRestartFrequencyHigh`

The Grafana dashboard was updated to visualize:

- target availability
- firing alert count
- order-service database health
- request rate
- p95 latency
- container CPU usage
- container memory utilization
- container restart frequency
- 5xx error rate
- order database error rate
- business counters such as orders, logins, and chat messages

Alert delivery now flows through:

- Prometheus rule evaluation
- Alertmanager grouping and routing
- local webhook delivery to `alert-receiver`

This closes the previous gap where alerts were evaluated by Prometheus but not sent to any downstream notification component.

Container resource and restart metrics now come from a dedicated `container-metrics-exporter` service that reads Docker runtime statistics through the Docker socket. CPU and memory now use runtime container statistics, and restart frequency is derived from observed container start-time changes so it remains visible even when Docker Desktop does not increment `RestartCount` in the expected way.

## Capacity Planning Workflow

### Load Generation

The script `scripts/load-test.ps1` creates an authenticated user session and performs concurrent order-creation requests against:

- `POST /api/orders/orders`

Default parameters come from `.env`:

- `LOAD_TEST_CONCURRENCY`
- `LOAD_TEST_REQUESTS_PER_WORKER`
- `LOAD_TEST_PRODUCT_ID`

This makes the load test reproducible and easy to tune without editing the script.

### Metrics Used for Analysis

The current stack supports observation of:

- request rate
- p95 response time
- 5xx error rate
- container CPU usage
- container memory utilization
- container restart frequency
- order-service database connectivity
- order-service database connection errors

## Observations and Interpretation

Based on the current architecture, the order-service is the most likely bottleneck under increased load because each order request depends on:

- JWT verification through `auth-service`
- product validation through `product-service`
- PostgreSQL writes

The user-service and chat-service are also database-backed and should be observed during sustained traffic, but they are expected to be less resource-intensive than the order path for this workload.

The product-service is in-memory and stateless, so it is expected to scale more easily than the database-backed services.

## Scaling Strategy

### Vertical Scaling

For the current Docker Compose deployment, the first scaling action should be vertical tuning of:

- `order-service`
- `postgres`
- `prometheus` if metrics retention grows

This is why CPU and memory limits are now explicitly parameterized in `.env.example`.

### Horizontal Scaling

For future work, the most appropriate horizontal-scaling candidates are the stateless services:

- `auth-service`
- `product-service`
- `order-service` after validating database connection behavior

Horizontal scaling would require a load-balancing or orchestration layer. Kubernetes is relevant here as a next-step orchestration platform, but it is not implemented in this repository as part of the delivered Assignment 6 runtime.

If this project were migrated to Kubernetes, the existing `/health` endpoints would map naturally to `livenessProbe` and `readinessProbe`, Nginx would move behind an `Ingress`, service configuration would move into `ConfigMap` and `Secret` objects, and PostgreSQL would require persistent storage such as a `StatefulSet` with a `PersistentVolumeClaim`. This is included here as a forward-looking scaling path rather than as a delivered part of Assignment 6.

## Deliverables Mapping

The repository now contains the expected Assignment 6 artifacts:

- updated `docker-compose.yml` with restart policies and resource controls
- updated monitoring and alert rules
- configuration templates for `.env` and Terraform variables
- configuration validation automation
- load-test automation
- documentation of alerting and capacity-planning behavior

## How to Demonstrate

1. Run `.\scripts\validate-config.ps1`.
2. Start the stack with `docker compose up -d --build`.
3. Open Grafana and Prometheus.
4. Run `.\scripts\load-test.ps1`.
5. Capture screenshots of:
   - Docker container status
   - Prometheus targets
   - Grafana dashboard before load
   - Grafana dashboard during load
   - Grafana dashboard after recovery or stabilization
