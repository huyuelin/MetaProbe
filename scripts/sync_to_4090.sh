#!/bin/bash
# Sync code to 4090 server.
set -euo pipefail

REMOTE_HOST="hyl@124.220.80.30"
SSH_PORT="7040"
LOCAL_DIR="/Users/jackey/Desktop/idea_factory/icse2027/code"
REMOTE_DIR="~/metaprobe_code"

echo "=== Syncing MetaProbe code to 4090 server ==="
echo "Local:  $LOCAL_DIR"
echo "Remote: $REMOTE_HOST:$REMOTE_DIR"

rsync -avz --delete \
    --exclude '__pycache__' \
    --exclude '.git' \
    --exclude '*.pyc' \
    --exclude '.venv/' \
    --exclude 'logs/' \
    --exclude 'logs_setup_4090.log' \
    --exclude 'data/*.jsonl' \
    -e "ssh -p $SSH_PORT" \
    "$LOCAL_DIR/" "$REMOTE_HOST:$REMOTE_DIR/"

echo ""
echo "=== Sync complete ==="
echo "To run on server:"
echo "  ssh -p $SSH_PORT $REMOTE_HOST"
echo "  bash ~/metaprobe_code/scripts/setup_4090.sh"
