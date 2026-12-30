"""Prepare the source distribution locally. A healthy installation never needs the network."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

root = Path(__file__).resolve().parents[1]
os.chdir(root)
runtime = root / '.rcut-runtime'
media = runtime / 'media'
smart = root / '.smart-venv/Scripts/python.exe'

def download(url, dest, sha256):
    print('正在下载', dest.name, flush=True)
    with urllib.request.urlopen(url, timeout=90) as response, dest.open('wb') as stream:
        shutil.copyfileobj(response, stream)
    with dest.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != sha256:
            raise RuntimeError(f'{dest.name} 校验失败，请重新运行启动工具')

def usable(folder):
    try:
        subprocess.run([folder/'ffprobe.exe','-version'],check=True,stdout=subprocess.DEVNULL,timeout=10)
        listing=subprocess.check_output([folder/'ffmpeg.exe','-hide_banner','-encoders'],timeout=10)
        required={b'libx264',b'libx265',b'aac'}
        required.update(f'{codec}_{driver}'.encode() for codec in ('h264','hevc') for driver in ('nvenc','qsv','amf'))
        return required.issubset(listing.split())
    except (OSError, subprocess.SubprocessError):
        return False

def prepare_media():
    if usable(media):
        return
    existing = shutil.which('ffmpeg.exe')
    if not (media/"ffmpeg.exe").exists() and existing and usable(Path(existing).parent):
        return
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtime) as tmp:
        tmp=Path(tmp)
        name='ffmpeg-9.1-full_build-shared'
        archive=tmp/(name+'.7z')
        download('https://www.gyan.dev/ffmpeg/builds/packages/'+archive.name,archive,
                 '6bc6f09cd4379ed914489728044c1e0115861a9d47f7a1c07d71b8bec02708d7')
        tool=shutil.which('7z.exe')
        if not tool:
            tool=tmp/'7zr.exe'
            download('https://www.7-zip.org/a/7zr.exe',tool,
                     '256feca8e274e5da655e2a284fabafd9f554365eb164862089dacd4e8276d282')
        subprocess.run([tool,'e',archive,'-o'+str(media),'-y',name+'/bin/ffmpeg.exe',
                        name+'/bin/ffprobe.exe',name+'/bin/*.dll',name+'/LICENSE'],check=True)
        if not usable(media):
            raise RuntimeError('FFmpeg 组件无法启动')

def prepare_smart():
    check=[smart, 'install_smart.py', '--check']
    if smart.exists():
        try:
            if subprocess.run(check,stderr=subprocess.DEVNULL).returncode==0:
                return
        except OSError:
            pass
    print('正在准备智能裁剪组件',flush=True)
    subprocess.run([sys.executable,'-m','venv','.smart-venv'],check=True)
    subprocess.run([smart,'install_smart.py'],check=True)
    if subprocess.run(check).returncode:
        subprocess.run([smart,'install_smart.py','--repair'],check=True)
        subprocess.run(check,check=True)

print('正在检查视频工具组件…',flush=True)
prepare_media()
prepare_smart()
print('组件检查完成',flush=True)
