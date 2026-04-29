variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
}

variable "project_name" {
  description = "Name of the project"
  type        = string
}

variable "ami_id" {
  description = "AMI ID for EC2 instance (Ubuntu 22.04 LTS)"
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type. Use a type returned by aws ec2 describe-instance-types with free-tier-eligible=true."
  type        = string
}

variable "key_name" {
  description = "Name for the AWS key pair created by Terraform"
  type        = string
}

variable "vpc_cidr_block" {
  description = "CIDR block for the main VPC"
  type        = string
}

variable "public_subnet_cidr_block" {
  description = "CIDR block for the public subnet"
  type        = string
}

variable "availability_zone" {
  description = "Availability zone for the public subnet"
  type        = string
}

variable "public_route_cidr_block" {
  description = "CIDR block for the default public route"
  type        = string
}

variable "ssh_ingress_cidr_blocks" {
  description = "Allowed CIDR blocks for SSH access"
  type        = list(string)
}

variable "http_ingress_cidr_blocks" {
  description = "Allowed CIDR blocks for HTTP access"
  type        = list(string)
}

variable "grafana_ingress_cidr_blocks" {
  description = "Allowed CIDR blocks for Grafana access"
  type        = list(string)
}

variable "prometheus_ingress_cidr_blocks" {
  description = "Allowed CIDR blocks for Prometheus access"
  type        = list(string)
}

variable "internal_service_ingress_cidr_blocks" {
  description = "Allowed CIDR blocks for internal service-to-service ports"
  type        = list(string)
}

variable "internal_service_from_port" {
  description = "First port in the internal microservices port range"
  type        = number
}

variable "internal_service_to_port" {
  description = "Last port in the internal microservices port range"
  type        = number
}

variable "root_volume_size" {
  description = "Root EBS volume size in GiB"
  type        = number
}

variable "root_volume_type" {
  description = "Root EBS volume type"
  type        = string
}

variable "ec2_swap_size_mb" {
  description = "Swap size to provision on the EC2 instance in MiB"
  type        = number
}

variable "docker_compose_version" {
  description = "Docker Compose version installed by EC2 bootstrap"
  type        = string
}

variable "ec2_app_directory" {
  description = "Application directory created on the EC2 instance"
  type        = string
}
