#!/bin/sh
# Installs mlr once for this whole machine:
#   ~/.mlr/venv     the tool, in its own Python environment (with mrm, the resource manager it uses)
#   ~/.mlr/bin      the mlr command (also linked into ~/.local/bin)
#   ~/.mlr/engines  inference engines, each in its own folder, installed the first time you use one
#   ~/.mlr/models   models you pull, kept under the max_disk_gb limit
# and, if Claude Code is installed, the mlr plugin. Safe to run again to upgrade.
set -e
REPO="broomstick-ai/mac-llm-runner"
DIR="${MLR_HOME:-$HOME/.mlr}"
HERE=$(cd "$(dirname "$0")" 2>/dev/null && pwd)
SRC="git+https://github.com/$REPO"
[ -f "$HERE/mlr/engines.py" ] && SRC="$HERE"   # running from a checkout of this repo

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || { echo "mlr runs on Apple-silicon Macs only."; exit 1; }
command -v python3 >/dev/null || { echo "mlr needs Python 3.9 or newer (python3 was not found)."; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "mlr needs Python 3.9 or newer."; exit 1; }

echo "Installing mlr into $DIR ..."
python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install --quiet --upgrade pip
"$DIR/venv/bin/pip" install --quiet --upgrade "$SRC"
mkdir -p "$DIR/bin" "$HOME/.local/bin"
for cmd in mlr mrm; do
  ln -sf "$DIR/venv/bin/$cmd" "$DIR/bin/$cmd"
  [ "$cmd" = mrm ] && [ -e "$HOME/.local/bin/mrm" ] && continue   # keep an mrm you installed yourself
  ln -sf "$DIR/venv/bin/$cmd" "$HOME/.local/bin/$cmd"
done
"$DIR/bin/mlr" status

if command -v claude >/dev/null; then
  echo "Adding the Claude Code plugin ..."
  [ -f "$HERE/mlr/engines.py" ] && MARKET="$HERE" || MARKET="$REPO"
  claude plugin marketplace add "$MARKET" || true
  claude plugin install mlr@mlr || echo "Could not install the plugin. In Claude Code run: /plugin install mlr@mlr"
else
  echo "Claude Code was not found, so the plugin was skipped. mlr still works from any terminal."
fi

case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Note: add $HOME/.local/bin to your PATH to type 'mlr' in a terminal." ;; esac
echo "Done. Try: mlr search qwen"
