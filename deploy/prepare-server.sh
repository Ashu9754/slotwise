#!/usr/bin/env bash
# Prepare a fresh Ubuntu server. Run once, as root: bash prepare-server.sh
set -euo pipefail
NAME=deploy

if [ ! -s /root/.ssh/authorized_keys ]; then
  echo "Add your SSH key first. Without it this script would lock you out." >&2
  exit 1
fi

apt-get update -q
apt-get install -yq ca-certificates curl git unattended-upgrades
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh

# A user for daily work, who signs in with the same key as root does now
id "$NAME" >/dev/null 2>&1 || adduser --disabled-password --gecos "" "$NAME"
usermod -aG docker "$NAME"
install -d -m 700 -o "$NAME" -g "$NAME" "/home/$NAME/.ssh"
install -m 600 -o "$NAME" -g "$NAME" \
  /root/.ssh/authorized_keys "/home/$NAME/.ssh/authorized_keys"

# Keys only. The first value that sshd reads counts, hence the name 00-
cat > /etc/ssh/sshd_config.d/00-keys-only.conf <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
CONF
sshd -t
systemctl reload ssh

# Security updates without asking
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
  > /etc/apt/apt.conf.d/20auto-upgrades
echo "Done. Keep this window open, and try in a new one: ssh $NAME@<address>"
