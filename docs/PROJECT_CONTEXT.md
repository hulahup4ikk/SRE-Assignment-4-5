# Project Context

## Purpose

This repository is a university assignment project for a containerized microservices system with:

- FastAPI backend services
- Nginx frontend and reverse proxy
- PostgreSQL for order, user, and chat persistence
- Prometheus and Grafana for monitoring
- Terraform for AWS infrastructure
- Incident simulation and postmortem documentation

The project is intended to satisfy Assignment 4-5 style requirements: microservices, Docker Compose deployment, Terraform infrastructure, monitoring, and an incident response simulation.

## High-Level Architecture

Browser traffic goes to Nginx on port 80.

Nginx serves the frontend and proxies API calls to backend services:

- `/api/auth/*` -> auth-service
- `/api/products/*` -> product-service
- `/api/orders/*` -> order-service
- `/api/users/*` -> user-service
- `/api/chat/*` -> chat-service

Services:

- `auth-service`: JWT authentication
- `product-service`: product catalog
- `order-service`: authenticated order creation and order lookup, uses PostgreSQL plus product validation
- `user-service`: persistent PostgreSQL-backed user data
- `chat-service`: persistent PostgreSQL-backed messaging, depends on `auth-service` and `user-service`

Monitoring:

- Prometheus scrapes `/metrics` from all FastAPI services
- Grafana is provisioned with a Prometheus datasource and a prebuilt dashboard

## Main Runtime Ports

Local host ports from `.env` and consumed by `docker-compose.yml`:

- `80` -> nginx
- `3000` -> grafana
- `5432` -> postgres
- `8000` -> auth-service
- `8001` -> product-service
- `8002` -> order-service
- `8003` -> user-service
- `8004` -> chat-service
- `9090` -> prometheus

These runtime ports are now parameterized through `.env` instead of being hardcoded in `docker-compose.yml`.

## Key Files

Infrastructure:

- `terraform/main.tf`: AWS resources
- `terraform/variables.tf`: Terraform variables
- `terraform/outputs.tf`: Terraform outputs
- `terraform/terraform.tfvars`: active Terraform values
- `terraform/terraform.tfvars.example`: example values
- `terraform/user_data.sh`: EC2 bootstrap script

Application:

- `.env`: local runtime configuration for Docker Compose and scripts
- `.env.example`: tracked runtime configuration template
- `docker-compose.yml`: local and EC2 runtime stack
- `frontend/index.html`: frontend UI
- `nginx/nginx.conf`: reverse proxy config
- `nginx/Dockerfile`: frontend/nginx image
- `services/*/main.py`: FastAPI app entrypoints
- `services/*/Dockerfile`: per-service images

Monitoring:

- `monitoring/prometheus/prometheus.yml`: scrape config
- `monitoring/prometheus/alerts.yml`: alert rules
- `monitoring/grafana/dashboards/microservices-dashboard.json`: provisioned dashboard

Docs:

- `README.md`
- `docs/deployment-guide.md`
- `docs/incident-report.md`
- `docs/postmortem.md`
- `docs/terraform-report.md`
- `docs/SUBMISSION_SUMMARY.md`

Scripts:

- `setup.sh`: one-command local setup for bash environments
- `scripts/test.sh`: bash integration checks
- `scripts/test.ps1`: PowerShell integration checks
- `scripts/simulate-incident.sh`: bash incident simulation
- `scripts/simulate-incident.ps1`: PowerShell incident simulation

## Current Terraform Design

Terraform currently creates:

- VPC
- public subnet
- internet gateway
- public route table
- security group
- EC2 instance
- Elastic IP
- AWS key pair from a Terraform-generated TLS private key
- local `.pem` key file

Key Terraform variables currently defined:

- `aws_region`
- `project_name`
- `ami_id`
- `instance_type`
- `key_name`
- `vpc_cidr_block`
- `public_subnet_cidr_block`
- `availability_zone`
- `public_route_cidr_block`
- `ssh_ingress_cidr_blocks`
- `http_ingress_cidr_blocks`
- `grafana_ingress_cidr_blocks`
- `prometheus_ingress_cidr_blocks`
- `internal_service_ingress_cidr_blocks`
- `internal_service_from_port`
- `internal_service_to_port`
- `root_volume_size`
- `root_volume_type`
- `ec2_swap_size_mb`
- `docker_compose_version`
- `ec2_app_directory`

Current EC2 default instance type is `t3.small`, because it was confirmed as Free Tier eligible on the tested AWS account. Earlier attempts with `t3.medium` and `t2.micro` failed for that account.

The generated SSH private key is written to:

- `terraform/microservices-platform-key.pem`

On Windows, SSH required manual ACL tightening on the `.pem` file before it could be used by OpenSSH.

## Important AWS Deployment Detail

Terraform does **not** fully deploy the application.

`terraform/user_data.sh` only:

- updates the system
- creates swap
- installs Docker
- installs docker-compose
- installs AWS CLI

It does **not**:

- copy the project to EC2
- run `docker compose up`

So after `terraform apply`, the EC2 instance exists, but the sites will not open until the project files are copied to the server and Docker Compose is started manually.

## Current PowerShell Deployment Flow

Typical Windows flow after `terraform apply`:

1. Get public IP with `terraform output -raw public_ip`
2. Fix key permissions if SSH rejects the `.pem`
3. Create app directory on EC2 via SSH
4. Copy project folders via `scp`
5. SSH into EC2
6. Run `docker compose up -d --build`

This flow is documented in `docs/deployment-guide.md`.

## Frontend State

The frontend is no longer just a health dashboard.

It currently supports:

- login via auth-service
- registration via auth-service
- product listing
- order creation
- authenticated chat conversation loading and message sending
- service health display
- links to Prometheus and Grafana based on current hostname

The frontend is plain HTML/CSS/JS, not React.

## Monitoring State

Prometheus:

- scrapes all FastAPI services
- no longer scrapes nginx `/health` as a Prometheus target
- loads alert rules from `monitoring/prometheus/alerts.yml`

Key alert rules:

- `OrderServiceDatabaseDisconnected`
- `OrderServiceDatabaseErrors`

Grafana:

- has a provisioned dashboard
- shows target status, DB connectivity, request rate, p95 latency, DB errors, orders, logins, and messages

## Order Service Incident Behavior

The intended incident is a broken order-service DB port stored in `.env`:

- normal: `ORDER_DB_PORT=5432`
- incident: `ORDER_DB_PORT=5433`

What happens during the incident:

- order-service health endpoint returns HTTP `503`
- Prometheus sees DB connectivity metric drop
- Grafana shows Order DB disconnected
- frontend health panel marks Orders as unhealthy

The incident scripts automate this.

## Known Changes Already Made

The project was previously adjusted in these ways:

1. Healthcheck fix:
   Python service Docker images now install `curl`, so Compose healthchecks work.

2. Order service health behavior:
   `order-service` now returns `503` on DB outage and exports `order_database_connected`.

3. Nginx Dockerfile fix:
   `nginx/Dockerfile` was corrected to copy `nginx/nginx.conf` from the proper path.

4. Windows support:
   PowerShell test and incident scripts were added because bash/WSL execution was unreliable in the user's environment.

5. Terraform key management:
   Terraform now creates the AWS key pair and writes the `.pem` locally.

6. AWS sizing adjustment:
   Terraform instance type was changed to `t3.small` because the tested AWS account only allowed certain Free Tier eligible types.

7. Data and chat upgrade:
   `user-service` and `chat-service` now persist their state in PostgreSQL, while `chat-service` still requires JWT authentication, validates both participants through `user-service`, and exposes conversation history endpoints for the frontend.

## Validation History

The project has previously passed these checks in this workspace:

- `terraform fmt -check`
- `terraform validate`
- `docker compose config --quiet`
- `docker compose build`
- local `docker compose up -d`
- PowerShell integration test script with successful API checks
- Prometheus targets UP locally
- Grafana dashboard present locally
- PowerShell incident simulation: break produced order-service `503`, then fix restored service

Cloud app deployment was not fully automatic; it depended on manual `scp` + `ssh` + `docker compose up`.

## Current Gaps / Caveats

This section is important for another AI to understand before making changes.

1. EC2 app deployment is manual.
   Terraform only provisions infrastructure and bootstrap packages.

2. Bash scripts may not be reliable on the user's Windows machine.
   PowerShell scripts are the more dependable path there.

## If Another AI Needs To Continue

Recommended assumptions:

- Treat `.env` as the runtime source of truth for local ports, credentials, and service URLs.
- Treat `docker-compose.yml` as the wiring layer that consumes `.env`.
- Treat `terraform/main.tf`, `terraform/variables.tf`, and `terraform/user_data.sh` as infrastructure source of truth.
- Prefer PowerShell commands when instructing this user on Windows.
- Do not assume the app starts on EC2 right after `terraform apply`; it does not.
- If asked about teacher compliance, answer that AWS infrastructure values are in Terraform variables and runtime values are in `.env`.

Recommended next improvements:

1. Automate EC2 application deployment, if desired, via cloud-init, provisioning, or archive upload workflow.
2. Add one final single-source status doc for submission if the teacher wants concise evidence.
