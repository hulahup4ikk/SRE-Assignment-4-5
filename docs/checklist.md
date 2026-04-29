# Deployment Verification Checklist

## Pre-Deployment
- [ ] AWS credentials configured (`aws configure`)
- [ ] Terraform installed (>= 1.2.0)
- [ ] Docker and Docker Compose installed
- [ ] `terraform.tfvars` reviewed
- [ ] Terraform-generated private key stored locally after apply

## Terraform Deployment
- [ ] `terraform init` completes successfully
- [ ] `terraform plan` shows expected resources
- [ ] `terraform apply` completes without errors
- [ ] `terraform output` shows valid public IP

## Application Deployment
- [ ] Project files copied to EC2 instance
- [ ] `docker compose up -d --build` starts all containers
- [ ] All containers show `Up` status

## Service Verification
- [ ] `curl http://<IP>/health` returns 200
- [ ] `curl http://<IP>/api/auth/health` returns 200
- [ ] `curl http://<IP>/api/products/health` returns 200
- [ ] `curl http://<IP>/api/orders/health` returns 200
- [ ] `curl http://<IP>/api/users/health` returns 200
- [ ] `curl http://<IP>/api/chat/health` returns 200

## API Testing
- [ ] Login API returns valid JWT token
- [ ] Product list API returns products
- [ ] Order creation API works (with valid DB config)
- [ ] User list API returns users
- [ ] Chat message API works
- [ ] `.\scripts\test.ps1` passes on Windows PowerShell

## Monitoring Verification
- [ ] Prometheus accessible at `http://<IP>:9090`
- [ ] All targets showing `UP` in Prometheus
- [ ] Grafana accessible at `http://<IP>:3000`
- [ ] Dashboard loads with service health panels
- [ ] Metrics are being collected from all services

## Incident Simulation (Assignment 4)
- [ ] `./scripts/simulate-incident.sh break` introduces the bug
- [ ] `.\scripts\simulate-incident.ps1 break` introduces the bug on Windows PowerShell
- [ ] Grafana shows Order Service database health as disconnected
- [ ] Prometheus shows `OrderServiceDatabaseDisconnected` or DB connection errors
- [ ] `./scripts/simulate-incident.sh fix` resolves the issue
- [ ] All services return to healthy state

## Screenshots Required
- [ ] Running containers (`docker compose ps`)
- [ ] Grafana dashboard showing all services
- [ ] Prometheus targets page
- [ ] System before incident (all healthy)
- [ ] System during incident (Order database health disconnected)
- [ ] System after resolution (all healthy)
- [ ] Terraform apply output
- [ ] Application frontend

## Cleanup (when done)
- [ ] `docker compose down -v` (local)
- [ ] `terraform destroy` (AWS)
