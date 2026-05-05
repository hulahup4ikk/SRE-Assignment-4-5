# Microservices Platform with Terraform Infrastructure

## Overview

This project is a containerized microservices platform for the Assignment 4-6 requirements. It combines FastAPI services, a JavaScript frontend served by Nginx, PostgreSQL, Docker Compose, Prometheus, Grafana, and Terraform-based AWS infrastructure.

## Architecture

```text
Browser
  |
  v
Nginx API Gateway / Frontend :80
  |
  +-- Auth Service    :8000 --> User Service :8000
  +-- Product Service :8000
  +-- Order Service   :8000 --> Auth Service :8000
  +-- Order Service   :8000 --> Product Service :8000
  +-- Order Service   :8000 --> PostgreSQL :5432
  +-- User Service    :8000 --> PostgreSQL :5432
  +-- Chat Service    :8000 --> Auth Service :8000
  +-- Chat Service    :8000 --> User Service :8000
  +-- Chat Service    :8000 --> PostgreSQL :5432

Prometheus :9090 --> /metrics on all FastAPI services
Grafana    :3000 --> Prometheus datasource and dashboard
```

## Technology Stack

| Component | Technology |
|-----------|------------|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript served via Nginx |
| Database | PostgreSQL |
| Containerization | Docker |
| Orchestration | Docker Compose |
| Monitoring | Prometheus and Grafana |
| Infrastructure | Terraform on AWS |

## Services

| Service | Access | Description |
|---------|-----------|-------------|
| Auth Service | Internal only | JWT authentication |
| Product Service | Internal only | Product catalog |
| Order Service | Internal only | Order creation with PostgreSQL |
| User Service | Internal only | PostgreSQL-backed user profiles and password hashes |
| Chat Service | Internal only | JWT-authenticated PostgreSQL-backed messaging |
| Nginx | 80 | Frontend and reverse proxy |
| Prometheus | 9090 | Metrics and alert rules |
| Grafana | 3000 | Monitoring dashboard |
| PostgreSQL | Internal only | Shared application database for orders, users, and chat messages |

## User Ownership Boundary

`user-service` is the only owner of user data in this project. It creates users, enforces uniqueness on `username` and `email`, stores `password_hash`, and serves user records to other services.

`auth-service` no longer has its own user table or direct user storage access. For login and registration it calls `user-service` over the internal Docker network, verifies passwords with bcrypt, and issues JWT tokens. This keeps authentication separate from user data ownership and avoids a shared database boundary.

Inside Docker Compose, `auth-service` uses `http://user-service:8000` because service-to-service traffic targets the container port. Internal services and PostgreSQL are no longer published on host ports; they stay reachable only on the Compose network.

## Local Quick Start

Prerequisites:

- Docker Desktop or Docker Engine
- Docker Compose

Create the local runtime config:

```bash
cp .env.example .env
```

Validate the runtime configuration before deployment:

```powershell
.\scripts\validate-config.ps1
```

Start the full stack:

```bash
docker compose up -d --build
docker compose ps
```

Open:

- Application: http://localhost
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000
- Alertmanager: http://localhost:9093
- Grafana credentials: from `.env` via `GF_SECURITY_ADMIN_USER` / `GF_SECURITY_ADMIN_PASSWORD`

Run basic checks:

```bash
curl http://localhost/health
curl http://localhost/api/auth/health
curl http://localhost/api/products/health
curl http://localhost/api/orders/health
curl http://localhost/api/users/health
curl http://localhost/api/chat/health
```

Register a user before the first login:

```bash
curl -X POST http://localhost/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"demo-user","email":"demo-user@example.com","password":"Password123"}'
```

## Configuration

Runtime and Docker Compose settings live in `.env`. The repository includes `.env.example` as the tracked template. Service URLs, published ports, database credentials, JWT settings, Grafana credentials, and incident-test DB port values are now read from `.env`.

AWS infrastructure settings live in Terraform variables. Use `terraform/terraform.tfvars` for active values and `terraform/terraform.tfvars.example` as the template. VPC CIDRs, subnet placement, ingress CIDR ranges, root volume settings, and EC2 bootstrap parameters are now driven by Terraform variables instead of hardcoded `main.tf` values.

Assignment 6 resource tuning defaults are also parameterized in `.env.example`, including CPU and memory limits for each service so the stack can be adjusted during capacity testing without rewriting `docker-compose.yml`.

## API Gateway Paths

| Gateway Path | Backend Endpoint |
|--------------|------------------|
| `POST /api/auth/login` | `POST /login` |
| `POST /api/auth/register` | `POST /register` |
| `GET /api/products/products` | `GET /products` |
| `POST /api/orders/orders` | `POST /orders` |
| `GET /api/users/users` | `GET /users` |
| `POST /api/chat/messages` | `POST /messages` |
| `GET /api/chat/conversations/{user1_id}/{user2_id}` | `GET /conversations/{user1_id}/{user2_id}` |

Notes:

- `POST /api/auth/register` creates the user through `user-service` and returns a JWT plus the created public user payload.
- `GET /users/by-username/{username}` exists only for internal service-to-service authentication. It is protected in `user-service` and not exposed through the public Nginx gateway.
- `user-service` persists users in PostgreSQL and remains the only owner of user records and password hashes.
- `POST /api/orders/orders` requires a Bearer token. `order-service` derives `user_id` from the verified JWT, validates product existence and stock through `product-service`, and calculates pricing on the backend instead of trusting client input.
- Chat requests require a Bearer token. `chat-service` verifies the JWT through `auth-service`, validates both chat participants through `user-service`, and stores conversation history in PostgreSQL.

## Monitoring

Each FastAPI service exposes `/metrics`. Prometheus scrapes the service containers through the internal Docker network. Grafana is provisioned with a Prometheus datasource and a dashboard for:

- Prometheus target status
- Order database connectivity
- Firing alert count
- Request rate
- p95 response time
- Per-service CPU usage
- Per-service memory usage
- 5xx error rate
- Order database error rate
- Created orders, logins, and chat messages

Prometheus alert rules are defined in `monitoring/prometheus/alerts.yml`. Assignment 6 adds alert coverage for:

- microservice target downtime
- elevated 5xx error rates
- high p95 response time
- sustained service CPU usage
- sustained service memory usage
- order-service database connectivity failures

Prometheus now forwards alerts to Alertmanager, and Alertmanager forwards them to the local `alert-receiver` service via webhook. This means alerts are no longer only evaluated locally; they now move through a real alert pipeline that can later be replaced with email, Slack, or Telegram integrations.

Container-level runtime metrics now come from `container-metrics-exporter`, which reads Docker stats through the Docker socket and exposes:

- container CPU usage percent
- container memory usage and memory utilization percent
- container restart count and container start timestamps, which Grafana and Prometheus convert into restart frequency windows using observed start-time changes

This replaces the earlier process-only approximation for CPU and memory panels.

## Automation and Capacity Planning

Assignment 6 extends the stack with operational automation and repeatable capacity-planning workflows:

- Docker Compose restart policies are set to `unless-stopped` for the application, database, and monitoring containers.
- Gateway and service health checks are used to verify readiness and to shorten recovery after transient failures.
- `scripts/validate-config.ps1` validates `.env`, checks the tracked templates, and runs `docker compose config --quiet` before deployment.
- `scripts/load-test.ps1` performs concurrent authenticated order creation requests so Prometheus and Grafana can be used for load observation.
- Service CPU and memory limits are parameterized in `.env.example` to support controlled vertical scaling experiments.

Run the Windows load test:

```powershell
.\scripts\load-test.ps1
```

The current repository does not implement Kubernetes manifests. For Assignment 6, horizontal scaling and orchestration with platforms such as Kubernetes are documented as proposed next-step strategies rather than part of the delivered runtime.

## Incident Simulation

The incident scenario breaks the Order Service database connection by changing `ORDER_DB_PORT` in `.env` from the normal value to the incident value.

```bash
./scripts/simulate-incident.sh break
./scripts/simulate-incident.sh status
./scripts/simulate-incident.sh fix
```

On Windows PowerShell:

```powershell
.\scripts\simulate-incident.ps1 break
.\scripts\simulate-incident.ps1 status
.\scripts\simulate-incident.ps1 fix
```

Expected behavior during the incident:

- `GET /api/orders/health` returns HTTP 503.
- The frontend marks Orders as unhealthy.
- Grafana shows Order Service database health as disconnected.
- Prometheus alert `OrderServiceDatabaseDisconnected` becomes active.

## Terraform Deployment

Terraform provisions:

- VPC and public subnet
- Internet Gateway and route table
- Security group rules for SSH, HTTP, Grafana, and Prometheus
- EC2 instance, defaulting to `t3.small` because it is Free Tier eligible on the tested account and has enough memory for the Docker stack
- Elastic IP
- AWS key pair generated from a Terraform-created SSH private key
- EC2 bootstrap from a variable-driven `terraform/bootstrap.sh` template

```bash
cd terraform
terraform init
terraform plan
terraform apply
terraform output
```

The generated private key is written to `terraform/<key_name>.pem` and is ignored by `.gitignore`.

Example SSH after apply:

```bash
ssh -i microservices-platform-key.pem ubuntu@<public_ip>
```

Copy and run the application on EC2:

```bash
scp -i microservices-platform-key.pem -r ../microservices-terraform-project ubuntu@<public_ip>:/opt/
ssh -i microservices-platform-key.pem ubuntu@<public_ip>
cd /opt/microservices-terraform-project
docker compose up -d --build
```

## Cleanup

```bash
docker compose down -v
cd terraform
terraform destroy
```
