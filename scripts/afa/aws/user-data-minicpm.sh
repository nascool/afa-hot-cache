#!/bin/bash
# AFA AWS Vision Prototype — plug-and-play (v5).
# Install → hydrate → run. Manual stop required.
# Safety: $50 budget alarm (already set) will email if forgotten.

set -euo pipefail
exec > >(tee -a /var/log/afa-bootstrap.log) 2>&1

log() { echo "[$(date -Iseconds)] $*"; }
log "AFA bootstrap START"

apt-get update -y
apt-get install -y build-essential cmake git curl python3-pip libopenblas-dev jq

# rclone
curl -s https://rclone.org/install.sh | bash
mkdir -p /root/.config/rclone
umask 077
printf '%s' "$RCLONE_CONF_B64" | base64 -d > /root/.config/rclone/rclone.conf
chmod 600 /root/.config/rclone/rclone.conf
unset RCLONE_CONF_B64

# llama.cpp (pinned)
LLAMA_CPP_COMMIT="${LLAMA_CPP_COMMIT:-b3617}"
cd /opt
git clone https://github.com/ggerganov/llama.cpp.git
cd llama.cpp && git checkout "$LLAMA_CPP_COMMIT"
cmake -B build -DLLAMA_OPENBLAS=ON -DLLAMA_NATIVE=ON
cmake --build build --config Release -j"$(nproc)"

# Hydrate model
mkdir -p /var/afa/models
rclone copy MODELSTORE_DRIVE:AFA/modelstore/vision-prototype/ /var/afa/models/ --progress

# Systemd service
cat > /etc/systemd/system/afa-vision.service <<EOF
[Unit]
Description=AFA Vision (MiniCPM-V-2.6)
After=network-online.target
[Service]
ExecStart=/opt/llama.cpp/build/bin/llama-server \\
    -m /var/afa/models/minicpm-v-2.6-q4.gguf \\
    --mmproj /var/afa/models/minicpm-v-2.6-mmproj.gguf \\
    --host 0.0.0.0 --port 8080 -c 4096 -t $(nproc)
Restart=on-failure
[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now afa-vision.service

log "AFA bootstrap COMPLETE — server on :8080"
log "REMINDER: this instance does NOT auto-stop. Manual terminate required."
log "  From laptop: python -m awscli ec2 terminate-instances --instance-ids <ID>"
