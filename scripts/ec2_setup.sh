#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 EC2 instance: installs Docker,
# the Docker Compose plugin and Git, and lets the current user run Docker.
#
# Usage (on the EC2 instance):  bash scripts/ec2_setup.sh
set -euo pipefail

if [[ "$(id -u)" -eq 0 ]]; then
    echo "Run this as your normal user (e.g. ubuntu), not root; it uses sudo where needed." >&2
    exit 1
fi

echo "==> Updating packages"
sudo apt-get update -y
sudo apt-get upgrade -y

echo "==> Installing Docker, Docker Compose v2 and Git"
sudo apt-get install -y docker.io docker-compose-v2 git curl

echo "==> Enabling Docker on boot"
sudo systemctl enable --now docker

echo "==> Allowing user '$USER' to run docker without sudo"
sudo usermod -aG docker "$USER"

echo
docker --version || true
docker compose version || sudo docker compose version
echo
echo "Done. Log out and SSH back in so the docker group membership takes effect."
