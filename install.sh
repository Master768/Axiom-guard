#!/usr/bin/env sh
set -eu

if ! command -v uvx >/dev/null 2>&1; then
  echo "Installing uv (required for zero-install uvx)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "Setting up AXIOM Guard in $(pwd)..."
uvx --from git+https://github.com/Master768/Axiom-guard axiom-init --target "$(pwd)" --plugin
echo "Done! Open or restart your AI IDE in $(pwd) to use AXIOM Guard."
