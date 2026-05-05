#!/bin/bash
set -e

# Update system
apt-get update && apt-get upgrade -y

# Add swap for small Free Tier instances
if [ ! -f /swapfile ]; then
  fallocate -l ${ec2_swap_size_mb}M /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=${ec2_swap_size_mb}
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
usermod -aG docker ubuntu

# Install Docker Compose
curl -L "https://github.com/docker/compose/releases/download/v${docker_compose_version}/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# Install AWS CLI
apt-get install -y awscli

# Create app directory
mkdir -p ${ec2_app_directory}
cd ${ec2_app_directory}

# Docker Compose will be copied here via SCP or created manually
# The docker-compose.yml content is available for reference

echo "Bootstrap complete. Ready for deployment."
