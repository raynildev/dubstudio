#!/usr/bin/env bash
# Keep both SDK (~/.kaggle) and CLI credentials outside the tracked tree.
set -euo pipefail
umask 077
root="$(cd "$(dirname "$0")/.." && pwd)/.local/kaggle"
export HOME="$root/home"
export KAGGLE_CONFIG_DIR="$HOME/.kaggle"
unset KAGGLE_API_TOKEN KAGGLE_USERNAME KAGGLE_KEY KAGGLE_TOKEN KAGGLE_CONFIG_PATH
mkdir -p "$KAGGLE_CONFIG_DIR"
chmod 700 "$HOME" "$KAGGLE_CONFIG_DIR"
exec "$root/venv/bin/kaggle" "$@"
