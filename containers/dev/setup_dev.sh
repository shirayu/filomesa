#!/usr/bin/env bash

set -x

personal_config=false
while (($#)); do
  case "$1" in
    --personal-config)
      personal_config=true
      ;;
    *)
      printf 'Usage: %s [--personal-config]\n' "$0" >&2
      exit 2
      ;;
  esac
  shift
done

mkdir -p ~/.ssh
chmod 700 ~/.ssh
install -m 600 /config/ssh/config ~/.ssh/config

if [[ "$personal_config" == true ]]; then
  git clone git@github.com:shirayu/dotfiles.git ~/.dotfiles
  ~/.dotfiles/setup.py

  mkdir -p ~/.config/nvim
  git clone git@github.com:shirayu/config_nvim.git ~/.config/nvim
  ~/.config/nvim/setup.sh load

  if compgen -G '/opt/codex-profiles/*.config.toml' >/dev/null; then
    mkdir -p ~/.codex
    ln -sfn /opt/codex-profiles/*.config.toml ~/.codex/
  fi

  echo 'alias codex="codex --dangerously-bypass-approvals-and-sandbox"' >>~/.zshenv
  echo 'alias copilot="copilot --allow-all-tools"' >>~/.zshenv
  echo 'alias claude="claude --dangerously-skip-permissions"' >>~/.zshenv
  exit 0
fi

mkdir -p ~/.cache

if ! command -v mise >/dev/null 2>&1; then
  curl -fsSL https://mise.run | sh
fi

if ! git -C /repo rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git clone git@github.com:shirayu/filomesa.git /repo
fi
mise trust /repo/mise.toml
cd /repo || exit 1
mise install
