"""Probe actual FFmpeg encode sessions, not just compiled-in drivers."""
import subprocess
import sys
import threading
from functools import lru_cache

DRIVERS = [('videotoolbox', 'Apple VideoToolbox')] if sys.platform == 'darwin' else [
    ('nvenc', 'NVIDIA NVENC'), ('qsv', 'Intel QSV'), ('amf', 'AMD AMF')]
SOFTWARE = {'h264': 'libx264', 'hevc': 'libx265'}
lock = threading.Lock()

def pixel_format(codec):
    return 'nv12' if codec.endswith(('_qsv', '_amf')) else 'yuv420p'

@lru_cache(maxsize=64)
def works(ff, codec, size, fps, bitrate):
    try:
        args = [ff, '-v', 'error', '-nostdin', '-f', 'lavfi', '-i',
                f'color=s={size}:r={fps}', '-frames:v', '2', '-c:v', codec,
                '-pix_fmt', pixel_format(codec), '-b:v', bitrate, '-f', 'null', '-']
        return subprocess.run(args, timeout=10, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

def choices(ff, family, size='1280x720', fps='30', bitrate='3M'):
    with lock:
        return [(family+'_'+driver, label) for driver,label in DRIVERS
                if works(ff, family+'_'+driver, size, fps, bitrate)]

def options(ff):
    items = []
    for family, title in [('h264','H.264'), ('hevc','H.265')]:
        found = choices(ff, family)
        label = found[0][1] if found else '软件编码'
        items.append(('auto_'+family, f'{title} · 自动（{label}）'))
        items.extend((codec, title+' · '+name) for codec,name in found)
        items.append((SOFTWARE[family], title+' · 软件编码'))
    return items

def select(ff, requested, size, fps, bitrate):
    for family, software in SOFTWARE.items():
        if requested == 'auto_'+family:
            for codec, _ in choices(ff, family):
                if works(ff, codec, size, fps, bitrate):
                    return codec
            return software
        if requested == software or requested in [family+'_'+d for d,_ in DRIVERS]:
            return requested
    raise ValueError('编码格式无效')
