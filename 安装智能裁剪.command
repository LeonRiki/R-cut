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
.smart-venv/bin/python - <<'PY'
import re
import subprocess
import sys
from pathlib import Path

blocks = re.findall(r'^```requirements\s*\n(.*?)^```\s*$', Path('README.md').read_text(), re.M | re.S)
if len(blocks) != 1:
    sys.exit('README.md 必须包含一个 requirements 依赖清单')
requirements = [line.strip() for line in blocks[0].splitlines() if line.strip() and not line.lstrip().startswith('#')]
if not requirements or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9.+_-]*', item) for item in requirements):
    sys.exit('依赖清单格式无效，应为 包名==版本号')
subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', *requirements], check=True)
PY
if [ "$?" -ne 0 ]; then
  echo '智能裁剪组件安装失败，请查看上方错误。'; read -r ignored; exit 1
fi
echo '智能裁剪组件已安装。请重新启动工具。'
read -r ignored
