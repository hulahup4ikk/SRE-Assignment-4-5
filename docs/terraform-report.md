# Assignment 5 Terraform Implementation Report

## Objective

The Terraform configuration provisions the cloud infrastructure required to run the containerized microservices platform on AWS in a reproducible way.

## Provisioned Resources

The configuration creates:

1. VPC with DNS support.
2. Public subnet with automatic public IP assignment.
3. Internet Gateway and route table for public HTTP access.
4. Security group rules for:
   - SSH on port 22
   - HTTP on port 80
   - Grafana on port 3000
   - Prometheus on port 9090
   - Internal microservice traffic on ports 8000-8004 inside the VPC
5. Terraform-generated AWS key pair for SSH access.
6. EC2 instance running Ubuntu with Docker and Docker Compose installed by `user_data.sh`.
7. Swap file for small Free Tier instances.
8. Elastic IP address for a stable public endpoint.

## Files

| File | Purpose |
|------|---------|
| `terraform/main.tf` | AWS provider, networking, security group, key pair, EC2, Elastic IP |
| `terraform/variables.tf` | Input variables |
| `terraform/terraform.tfvars` | Environment-specific variable values |
| `terraform/outputs.tf` | Public IP, URLs, instance ID, key information |
| `terraform/user_data.sh` | EC2 bootstrap script |

## Reproducibility

The infrastructure can be recreated with:

```bash
cd terraform
terraform init
terraform plan
terraform apply
```

Terraform also writes the generated SSH private key to `terraform/<key_name>.pem`. The file is ignored by `.gitignore` and should not be committed.

## Deployment Flow

After Terraform creates the EC2 instance, copy the project to the server and run Docker Compose:

```bash
PUBLIC_IP=$(terraform output -raw public_ip)
scp -i microservices-platform-key.pem -r ../microservices-terraform-project ubuntu@$PUBLIC_IP:/opt/
ssh -i microservices-platform-key.pem ubuntu@$PUBLIC_IP
cd /opt/microservices-terraform-project
docker compose up -d --build
```

## Outputs

Terraform returns:

- `public_ip`
- `app_url`
- `prometheus_url`
- `grafana_url`
- `instance_id`
- `vpc_id`
- `security_group_id`
- `key_pair_name`
- `private_key_path`
