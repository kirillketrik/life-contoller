#!/usr/bin/env bash
set -euo pipefail

deploy_user="life-controller-deploy"
deploy_pubkey="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICsa+OeNbG8TCi112ENMqI8/1Fm8xX1EGOywQIfJ+AWD life-controller-deploy@life-contoller"

if [[ "$EUID" -ne 0 ]]; then
  echo "Run this script as root (for example: sudo bash scripts/provision-deploy-user.sh)." >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1 || ! [[ -r /etc/os-release ]]; then
  echo "This bootstrap currently supports Debian and Ubuntu servers." >&2
  exit 1
fi

. /etc/os-release
case "${ID:-}" in
  debian)
    docker_repo="https://download.docker.com/linux/debian"
    docker_suite="${VERSION_CODENAME:-}"
    ;;
  ubuntu)
    docker_repo="https://download.docker.com/linux/ubuntu"
    docker_suite="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
    ;;
  *)
    echo "Unsupported Linux distribution: ${ID:-unknown}." >&2
    exit 1
    ;;
esac

if [[ -z "$docker_suite" ]]; then
  echo "Could not determine the Debian/Ubuntu release codename." >&2
  exit 1
fi

if ! id "$deploy_user" >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash "$deploy_user"
  passwd --lock "$deploy_user" >/dev/null
fi

if ! getent group docker >/dev/null 2>&1; then
  groupadd docker
fi
usermod --append --groups docker "$deploy_user"

install -d -o "$deploy_user" -g "$deploy_user" -m 0700 "/home/$deploy_user/.ssh"
authorized_keys="/home/$deploy_user/.ssh/authorized_keys"
touch "$authorized_keys"
grep -Fqx "$deploy_pubkey" "$authorized_keys" || printf '%s\n' "$deploy_pubkey" >> "$authorized_keys"
chown "$deploy_user:$deploy_user" "$authorized_keys"
chmod 0600 "$authorized_keys"

install -d -o "$deploy_user" -g "$deploy_user" -m 0750 /opt/life-controller
if [[ -f /opt/life-controller/.env ]]; then
  chown "$deploy_user:$deploy_user" /opt/life-controller/.env
  chmod 0600 /opt/life-controller/.env
fi

configure_docker_repository() {
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "$docker_repo/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  printf 'Types: deb\nURIs: %s\nSuites: %s\nComponents: stable\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/docker.asc\n' \
    "$docker_repo" "$docker_suite" "$(dpkg --print-architecture)" \
    > /etc/apt/sources.list.d/docker.sources
  apt-get update
}

if ! command -v docker >/dev/null 2>&1; then
  configure_docker_repository
  DEBIAN_FRONTEND=noninteractive apt-get install -y \
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
elif ! docker compose version >/dev/null 2>&1; then
  configure_docker_repository
  DEBIAN_FRONTEND=noninteractive apt-get install -y docker-compose-plugin
fi

systemctl enable --now docker
docker compose version
echo "Created/updated $deploy_user and installed Docker Compose. GitHub Actions can now deploy."
