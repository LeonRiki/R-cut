#!/bin/sh
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
SMART_PYTHON=""
for candidate in python3.12 python3.13; do
  if command -v "$candidate" >/dev/null 2>&1; then
    SMART_PYTHON="$(command -v "$candidate")"
    break
  fi
done
if [ -z "$SMART_PYTHON" ]; then
  echo '需要先安装 Python 3.12，例如：brew install python@3.12'
  read -r ignored
  exit 1
fi
"$SMART_PYTHON" -m venv .smart-venv || exit 1
.smart-venv/bin/python install_smart.py
if [ "$?" -ne 0 ]; then
  echo '智能裁剪组件安装失败，请查看上方错误。'; read -r ignored; exit 1
fi
echo '智能裁剪组件已安装。请重新启动工具。'
read -r ignored
