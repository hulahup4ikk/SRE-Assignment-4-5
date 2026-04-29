output "public_ip" {
  description = "Public IP address of the EC2 instance"
  value       = aws_eip.microservices.public_ip
}

output "instance_id" {
  description = "ID of the EC2 instance"
  value       = aws_instance.microservices.id
}

output "vpc_id" {
  description = "ID of the VPC"
  value       = aws_vpc.main.id
}

output "security_group_id" {
  description = "ID of the security group"
  value       = aws_security_group.microservices.id
}

output "key_pair_name" {
  description = "Name of the AWS key pair created for SSH access"
  value       = aws_key_pair.microservices.key_name
}

output "private_key_path" {
  description = "Local path to the generated SSH private key"
  value       = local_sensitive_file.private_key.filename
  sensitive   = true
}

output "grafana_url" {
  description = "URL for Grafana dashboard"
  value       = "http://${aws_eip.microservices.public_ip}:3000"
}

output "prometheus_url" {
  description = "URL for Prometheus"
  value       = "http://${aws_eip.microservices.public_ip}:9090"
}

output "app_url" {
  description = "URL for the main application"
  value       = "http://${aws_eip.microservices.public_ip}"
}
