# Source from the repository root using Bash. No global configuration is changed.
dubstudio_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$dubstudio_root/.local/bin:$dubstudio_root/.venv/bin:$PATH"
export PLAYWRIGHT_BROWSERS_PATH="$dubstudio_root/.local/browsers"
export npm_config_cache="$dubstudio_root/.local/npm-cache"
export PIP_CACHE_DIR="$dubstudio_root/.local/pip-cache"
export TMPDIR="$dubstudio_root/.local/tmp"
mkdir -p "$TMPDIR"
unset dubstudio_root
