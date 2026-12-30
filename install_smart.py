import re
import subprocess
import sys
from pathlib import Path

blocks = re.findall(r'^```requirements\s*\n(.*?)^```\s*$', Path('README.md').read_text(encoding='utf-8'), re.M | re.S)
if len(blocks) != 1:
    sys.exit('README.md 必须包含一个 requirements 依赖清单')
requirements = [line.strip() for line in blocks[0].splitlines() if line.strip() and not line.lstrip().startswith('#')]
if not requirements or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9.+_-]*', item) for item in requirements):
    sys.exit('依赖清单格式无效，应为 包名==版本号')
if '--check' in sys.argv:
    from importlib.metadata import version
    from smartcut.cut_video import smart_cut
    import av, numpy, tqdm
    sys.exit(0 if all(version(name)==pin for name,pin in (item.split('==') for item in requirements)) else 1)
flags=['--force-reinstall'] if '--repair' in sys.argv else []
subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir', *flags, *requirements], check=True)
