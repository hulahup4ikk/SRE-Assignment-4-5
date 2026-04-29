# Deployment Guide

## Local Deployment

### 1. Check Tools

```bash
docker --version
docker compose version
```

### 2. Start Services

```bash
cd microservices-terraform-project
cp .env.example .env
docker compose up -d --build
```

### 3. Verify Containers

```bash
docker compose ps
docker compose logs -f
```

### 4. Verify Endpoints

```bash
curl http://localhost/health
curl http://localhost/api/auth/health
curl -X POST http://localhost/api/auth/register -H "Content-Type: application/json" -d '{"username":"demo-user","email":"demo-user@example.com","password":"Password123"}'
curl http://localhost/api/products/health
curl http://localhost/api/orders/health
curl http://localhost/api/users/health
curl http://localhost/api/chat/health
```

### 5. Open Interfaces

- Application: http://localhost
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000
- Grafana login: values from `.env` (`GF_SECURITY_ADMIN_USER` / `GF_SECURITY_ADMIN_PASSWORD`)

## Configuration Files

- Local runtime settings and Docker Compose values live in `.env`.
- Use `.env.example` as the tracked template for ports, credentials, service URLs, and incident-test values.
- AWS infrastructure values live in `terraform/terraform.tfvars`.
- Use `terraform/terraform.tfvars.example` as the tracked template for region, AMI, instance type, network CIDRs, ingress CIDRs, disk settings, and EC2 bootstrap parameters.

## Service Responsibilities

- `user-service` owns user storage. It creates users, stores `password_hash`, persists them in PostgreSQL, and serves user records for internal lookups.
- `auth-service` owns authentication only. It validates credentials with bcrypt, issues JWTs, and talks to `user-service` over internal HTTP with `USER_SERVICE_URL`.
- `order-service` requires a Bearer token, derives the ordering user from JWT claims, validates product availability through `product-service`, and calculates prices on the backend.
- `chat-service` stores chat history in PostgreSQL, validates Bearer tokens through `auth-service`, and validates sender/receiver identities through `user-service`.
- This keeps user data ownership inside one service and avoids shared database access between `auth-service` and `user-service`.
- In this Compose stack `USER_SERVICE_URL` is `http://user-service:8000`, because containers talk to each other on the container port. `localhost:8003` is only the host-side published port.

## AWS Infrastructure Deployment

### 1. Prerequisites

- AWS account and credentials configured with `aws configure`
- Terraform >= 1.2.0
- Docker Compose deployment files from this repository

Terraform creates the EC2 key pair automatically. The key name is configured in `terraform/terraform.tfvars`.

### 2. Configure Variables

```hcl
aws_region    = "us-east-1"
project_name  = "microservices-platform"
ami_id        = "ami-0c7217cdde317cfec"
instance_type = "t3.small"
key_name      = "microservices-platform-key"
vpc_cidr_block                  = "10.0.0.0/16"
public_subnet_cidr_block        = "10.0.1.0/24"
availability_zone               = "us-east-1a"
public_route_cidr_block         = "0.0.0.0/0"
ssh_ingress_cidr_blocks         = ["0.0.0.0/0"]
http_ingress_cidr_blocks        = ["0.0.0.0/0"]
grafana_ingress_cidr_blocks     = ["0.0.0.0/0"]
prometheus_ingress_cidr_blocks  = ["0.0.0.0/0"]
internal_service_ingress_cidr_blocks = ["10.0.0.0/16"]
internal_service_from_port      = 8000
internal_service_to_port        = 8004
root_volume_size                = 20
root_volume_type                = "gp3"
ec2_swap_size_mb                = 2048
docker_compose_version          = "2.24.0"
ec2_app_directory               = "/opt/microservices"
```

### 3. Provision Infrastructure

```bash
cd terraform
terraform init
terraform plan
terraform apply
terraform output
```

Terraform creates `terraform/microservices-platform-key.pem`. Use this file for SSH.

### 4. Deploy the Application to EC2

```bash
PUBLIC_IP=$(terraform output -raw public_ip)
scp -i microservices-platform-key.pem -r ../microservices-terraform-project ubuntu@$PUBLIC_IP:/opt/
ssh -i microservices-platform-key.pem ubuntu@$PUBLIC_IP
cd /opt/microservices-terraform-project
docker compose up -d --build
```

PowerShell version:

```powershell
$PUBLIC_IP = terraform output -raw public_ip
ssh -i .\microservices-platform-key.pem ubuntu@$PUBLIC_IP "mkdir -p ~/microservices-terraform-project"
scp -i .\microservices-platform-key.pem -r ..\docker-compose.yml ..\frontend ..\monitoring ..\nginx ..\services ..\scripts ubuntu@${PUBLIC_IP}:~/microservices-terraform-project/
ssh -i .\microservices-platform-key.pem ubuntu@$PUBLIC_IP
```

Then run on the EC2 instance:

```bash
cd ~/microservices-terraform-project
docker compose up -d --build
docker compose ps
```

If `docker compose` is not available on the instance, use:

```bash
docker-compose up -d --build
docker-compose ps
```

### 5. Verify Cloud Deployment

```bash
curl http://$PUBLIC_IP/health
curl http://$PUBLIC_IP/api/auth/health
curl http://$PUBLIC_IP/api/products/health
curl http://$PUBLIC_IP/api/orders/health
```

Open:

- Application: `http://<public_ip>`
- Prometheus: `http://<public_ip>:9090`
- Grafana: `http://<public_ip>:3000`

## Incident Simulation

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

During the incident, Order Service health returns 503 and Grafana shows the Order Service database health panel as disconnected.
The incident scripts now toggle `ORDER_DB_PORT` in `.env` instead of editing `docker-compose.yml` directly.

## Troubleshooting

### Container Does Not Start

```bash
docker compose logs <service-name>
docker compose restart <service-name>
```

### Database Connection Issues

```bash
docker compose ps postgres
docker compose exec postgres psql -U postgres -d orders_db
```

### Terraform Errors

```bash
terraform fmt
terraform init -reconfigure
terraform validate
terraform state list
```
