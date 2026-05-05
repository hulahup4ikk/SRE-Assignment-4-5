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
- [ ] Alertmanager accessible at `http://<IP>:9093`
- [ ] Dashboard loads with service health panels
- [ ] Metrics are being collected from all services
- [ ] CPU and memory panels show values for all FastAPI services
- [ ] Container CPU and memory utilization panels show Docker runtime metrics
- [ ] Container restart frequency panel shows values
- [ ] Prometheus alerts for latency/error/capacity are loaded
- [ ] Alertmanager shows active or resolved alerts
- [ ] `docker compose logs alert-receiver` shows webhook deliveries when alerts fire

## Incident Simulation (Assignment 4)
- [ ] `./scripts/simulate-incident.sh break` introduces the bug
- [ ] `.\scripts\simulate-incident.ps1 break` introduces the bug on Windows PowerShell
- [ ] Grafana shows Order Service database health as disconnected
- [ ] Prometheus shows `OrderServiceDatabaseDisconnected` or DB connection errors
- [ ] `./scripts/simulate-incident.sh fix` resolves the issue
- [ ] All services return to healthy state

## Automation and Capacity Planning (Assignment 6)
- [ ] `.\scripts\validate-config.ps1` passes on Windows PowerShell
- [ ] `docker compose config --quiet` passes
- [ ] All runtime templates exist (`.env.example`, `terraform/terraform.tfvars.example`)
- [ ] Restart policies are present for application, database, and monitoring services
- [ ] `.\scripts\load-test.ps1` completes and produces request statistics
- [ ] Grafana shows request rate, p95 latency, CPU, memory, and error-rate trends during load
- [ ] Alert rules are visible in Prometheus
- [ ] Capacity observations documented in `docs/assignment6-report.md`

## Screenshots Required
- [ ] Running containers (`docker compose ps`)
- [ ] Grafana dashboard showing all services
- [ ] Prometheus targets page
- [ ] System before incident (all healthy)
- [ ] System during incident (Order database health disconnected)
- [ ] System after resolution (all healthy)
- [ ] Terraform apply output
- [ ] Application frontend
- [ ] Assignment 6 dashboard during load test

## Cleanup (when done)
- [ ] `docker compose down -v` (local)
- [ ] `terraform destroy` (AWS)
