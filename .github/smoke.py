"""Exercise the installed service with temporary media, without opening a browser."""
import json, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

root=Path(sys.argv[1]).resolve()
if sys.platform=='win32':
    service=root/'service/studio-service.exe'
    ff=root/'ffmpeg.exe'
    # Hosted runners may lack GPUs. Require the installed binaries to expose all backends.
    listed=subprocess.check_output([ff,'-hide_banner','-encoders'],text=True,encoding='utf-8')
    required={f'{codec}_{driver}' for codec in ('h264','hevc') for driver in ('nvenc','qsv','amf')}
    required.update(('libx264','libx265','aac','png'))
    missing=required-set(listed.split())
    assert not missing,missing
    print('Windows encoders:',sorted(required),flush=True)
    assert (root/'R-cut.exe').is_file() and (root/'WebView2Loader.dll').is_file()
else:
    service=root/'Resources/studio-service/studio-service'
    ff=root/'Helpers/media/ffmpeg'
proc=subprocess.Popen([str(service)],stdout=subprocess.PIPE)
try:
    url=proc.stdout.readline().decode().strip()
    page=urllib.request.urlopen(url,timeout=10).read().decode()
    token=re.search(r"'X-Token':'([\w-]+)'",page)[1]
    def post(route, **data):
        request=urllib.request.Request(url+route,json.dumps(data).encode(),{'X-Token':token})
        return json.load(urllib.request.urlopen(request,timeout=90))
    print(post('encoders'),flush=True)
    with tempfile.TemporaryDirectory() as folder:
        source=Path(folder)/'测试 video.mp4'
        subprocess.run([ff,'-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-c:a','aac','-t','5','-c:v','libx264','-g','25',source],check=True)
        image=source.with_suffix('.png')
        subprocess.run([ff,'-v','error','-i',source,'-frames:v','1',image],check=True)
        plan=post('fast-plan',path=str(source),cuts=[[1,2]])
        for route, cfg, expected in [
            ('fast-start',dict(plan=plan['plan']),4),
            ('start',dict(items=[dict(path=str(image),seconds=1)]+[dict(path=str(source))]*2,codec='auto_h264',bitrate=1200),11),
            ('trim-start',dict(path=str(source),cuts=[[1,2]],codec='auto_hevc',bitrate=1000),4),
            ('smart-start',dict(path=str(source),cuts=[[1.2,2.2]]),4)]:
            out=source.with_name(route+'.mp4')
            post(route,output=str(out),**cfg)
            for _ in range(600):
                status=post('status')
                if not status['running']: break
                time.sleep(.2)
            assert out.exists(),status
            info=post('probe',paths=[str(out)])['items'][0]
            assert info['audio'],info
            assert abs(info['duration']-expected)<.2,info
            assert info['video_codec']==('hevc' if route=='trim-start' else 'h264'),info
            subprocess.run([ff,'-v','error','-xerror','-i',out,'-f','null','-'],check=True)
            print(route,'passed',flush=True)
finally:
    proc.terminate()
    proc.wait(timeout=15)
