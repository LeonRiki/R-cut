#!/usr/bin/env python3
import sys, encoders
import json, os, secrets, shutil, subprocess, tempfile, threading, time, webbrowser, math, mimetypes, bisect, re
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = Path(__file__).resolve().parent
VERSION = '1.1.1'
SMART_PYTHON = ROOT / '.smart-venv' / ('Scripts/python.exe' if os.name=='nt' else 'bin/python')
SMART_COMMAND = [str(SMART_PYTHON), '-u', str(ROOT/'smart_worker.py')]
TOKEN = secrets.token_urlsafe(24)
FF = shutil.which('ffmpeg') or ('ffmpeg.exe' if os.name=='nt' else '/opt/homebrew/bin/ffmpeg')
PROBE = str(Path(FF).with_name('ffprobe.exe' if os.name=='nt' else 'ffprobe'))
state = dict(running=False, progress=0, message='准备就绪', output='')
lock = threading.Lock()
cancel = threading.Event()
media = {}
plans = {}

def publish_output(source, target):
    # Windows rename never replaces an existing destination, including on exFAT.
    if os.name == 'nt':
        os.rename(source, target)
    else:
        os.link(source, target)

def log_error(log):
    try:
        with Path(log).open('rb') as handle:
            handle.seek(0,2)
            handle.seek(max(0,handle.tell()-2000))
            return handle.read().decode('utf-8',errors='replace').strip()
    except OSError:
        return '未获得详细错误信息'

def workspace_page(initial_tab='merge'):
    """Mount existing editors once, with isolated styles and element IDs."""
    panels=[]
    for name,filename in [('merge','index.html'),('trim','trim.html')]:
        source=(ROOT/filename).read_text(encoding='utf-8')
        css=re.search(r'<style>(.*?)</style>',source,re.S).group(1)
        css=css.replace(':root',':host').replace('body{',':host{')
        main=re.search(r'<main>(.*?)</main>',source,re.S).group(1)
        main=re.sub(r'<header>.*?</header>','',main,count=1,flags=re.S)
        # Inline form handlers need to resolve their own editor's controls.
        main=main.replace('document.getElementById(', 'this.getRootNode().getElementById(')
        markup=f'<style>{css}\n:host{{display:block}}main{{padding:0;max-width:none;margin:0}}</style><main>{main}</main>'
        script=re.search(r'<script>(.*?)</script>',source,re.S).group(1)
        script=script.replace('document.getElementById(', 'root.getElementById(')
        script=script.replace('document.addEventListener(', 'root.addEventListener(')
        encoded=json.dumps(markup,ensure_ascii=False).replace('</','<\\/')
        panels.append(f'<script>(()=>{{const root=document.getElementById("panel-{name}").attachShadow({{mode:"open"}});root.innerHTML={encoded};\n{script}\n}})();</script>')
    return (ROOT/'workspace.html').read_text(encoding='utf-8').replace('__PANELS__','\n'.join(panels)).replace('__TOKEN__',TOKEN).replace('__INITIAL_TAB__',initial_tab)

def smart_unavailable(source):
    if not SMART_PYTHON.is_file():
        return '请先运行 install-smart.bat' if os.name=='nt' else '请先运行安装智能裁剪.command'
    if Path(source['path']).suffix.lower() != '.mp4' or source.get('video_codec') != 'h264':
        return '智能模式目前支持 H.264 编码的 MP4；此素材请使用完整重编码'
    if source.get('pix_fmt') != 'yuv420p' or source.get('field_order') not in ('progressive','unknown',None):
        return '智能模式目前支持逐行 8-bit YUV420 视频；此素材请使用完整重编码'
    if source.get('audio_codec') not in (None,'aac'):
        return '智能模式目前支持 AAC 音频或无声视频；此素材请使用完整重编码'
    return ''

def smart_render(source, kept, output):
    work=None
    process=None
    stop_watcher=threading.Event()
    started=time.monotonic()
    try:
        reason=smart_unavailable(source)
        if reason: raise ValueError(reason)
        work=Path(tempfile.mkdtemp(prefix='.video-merge-',dir=output.parent))
        log=work/'export.log'
        raw=work/'smart.mp4'; final=work/'result.mp4'
        job=work/'job.json'
        job.write_text(json.dumps(dict(path=source['path'],kept=kept,output=str(raw))))
        with log.open('ab') as err:
            process=subprocess.Popen([*SMART_COMMAND,str(job)],stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',errors='replace')
            def watch():
                while not stop_watcher.wait(.1):
                    if cancel.is_set() and process.poll() is None:
                        process.terminate()
                        try: process.wait(timeout=5)
                        except subprocess.TimeoutExpired: process.kill()
                        return
            watcher=threading.Thread(target=watch,daemon=True); watcher.start()
            detail=''
            for line in process.stdout:
                try: event=json.loads(line)
                except ValueError: continue
                for key in ('progress','message','stats'):
                    if key in event: state[key]=event[key]
                if 'error' in event: detail=event['error']
            process.wait()
            process.stdout.close()
            stop_watcher.set(); watcher.join(timeout=6)
            if cancel.is_set(): raise ValueError('已取消')
            if process.returncode: raise ValueError('智能裁剪失败，可改用完整重编码。'+(detail or log_error(log)))
        total=sum(b-a for a,b in kept)
        state['message']='正在封装 MP4，保留原视频与首条音轨'
        execute(['-y','-i',str(raw),'-map','0:v:0','-map','0:a:0?','-c','copy','-movflags','+faststart',str(final)],total,90,6,log)
        info=probe(final)
        if abs(info['duration']-total)>max(.25,len(kept)*.1):
            raise ValueError('智能裁剪输出时长校验未通过，请使用完整重编码')
        if (info['width'],info['height'],info['audio']) != (source['width'],source['height'],source['audio']):
            raise ValueError('智能裁剪输出轨道校验未通过，请使用完整重编码')
        # Decode short windows at joins; do not decode the entire long video.
        positions=[0.0]; elapsed=0
        for a,b in kept:
            elapsed+=b-a
            positions.append(max(0,elapsed-1))
        state['message']='正在检查切口附近的画面与音轨'
        for position in sorted(set(positions)):
            if cancel.is_set(): raise ValueError('已取消')
            execute(['-xerror','-ss',str(position),'-i',str(final),'-t','2','-map','0:v:0','-map','0:a:0?','-f','null','-'],2,96,3,log)
        if cancel.is_set(): raise ValueError('已取消')
        publish_output(final,output)
        stats=state.get('stats',{})
        state.update(progress=100,message=f'智能精确裁剪完成：复制约 {stats.get("copy_seconds",0):.1f} 秒，切口重编码约 {stats.get("recode_seconds",0):.1f} 秒，耗时 {time.monotonic()-started:.1f} 秒',output=str(output))
    except Exception as exc:
        state['message']=str(exc)
    finally:
        stop_watcher.set()
        if process and process.poll() is None:
            process.kill(); process.wait()
        if process and process.stdout:
            process.stdout.close()
        if work: shutil.rmtree(work)
        state['running']=False

def fast_plan(path, cuts):
    source=probe(path)
    duration=source['duration']; keep_ranges(duration,cuts)
    r=subprocess.run([PROBE,'-v','error','-select_streams','v:0','-show_packets','-show_entries','packet=pts_time,flags','-of','compact=p=0:nk=0',source['path']],capture_output=True,text=True,encoding='utf-8',errors='replace')
    if r.returncode: raise ValueError('无法读取关键帧')
    keys=[]
    for line in r.stdout.splitlines():
        fields=dict(field.split('=',1) for field in line.split('|') if '=' in field)
        if 'K' in fields.get('flags',''):
            try: t=float(fields['pts_time'])-source['start_time']
            except (ValueError,KeyError): continue
            if 0<=t<duration: keys.append(t)
    keys=sorted(set(keys))
    if not keys: raise ValueError('未找到可用的视频关键帧，无法安全确定无损切点')
    # Zero is the source boundary, not a claim that a keyframe exists there.
    # Keeping the original beginning is safe without inventing a new cut there.
    keys=sorted(set([0.0]+keys+[duration]))
    aligned=[]
    for a,b in cuts:
        a=float(a); b=float(b)
        aligned.append([keys[max(0,bisect.bisect_right(keys,a)-1)],keys[min(len(keys)-1,bisect.bisect_left(keys,b))]])
    kept=keep_ranges(duration,aligned)
    boundaries=sorted(set([0.0,duration]+[x for pair in kept for x in pair]))
    stat=Path(source['path']).stat()
    return dict(source=source, cuts=aligned, kept=kept, boundaries=boundaries, signature=[stat.st_size,stat.st_mtime_ns])

def fast_render(plan, output):
    work=None
    try:
        source=plan['source']; duration=source['duration']; bounds=plan['boundaries']
        work=Path(tempfile.mkdtemp(prefix='.video-merge-',dir=output.parent)); log=work/'export.log'
        state['message']='正在按关键帧分段复制（不重新编码）'
        execute(['-y','-i',source['path'],'-map','0:v:0','-map','0:a:0?','-c','copy','-avoid_negative_ts','disabled','-f','segment','-segment_times',','.join(str(x) for x in bounds[1:-1]),'-segment_time_delta','0.000001','-reset_timestamps','1',str(work/'part%04d.mp4')],duration,0,75,log)
        selected=[i for i,(a,b) in enumerate(zip(bounds,bounds[1:])) if any(a>=s-.00001 and b<=e+.00001 for s,e in plan['kept'])]
        manifest=work/'list.txt'
        manifest.write_text(''.join(f"file 'part{i:04d}.mp4'\n" for i in selected))
        expected=sum(b-a for a,b in plan['kept'])
        state['message']='正在无损拼接保留片段'
        temp=work/'result.mp4'
        execute(['-y','-f','concat','-safe','0','-i',str(manifest),'-map','0:v:0','-map','0:a:0?','-c','copy','-movflags','+faststart',str(temp)],expected,75,24,log)
        if abs(probe(temp)['duration']-expected)>max(.5,len(selected)*.2): raise ValueError('无损输出时长异常，请改用精确裁剪')
        if cancel.is_set(): raise ValueError('已取消')
        publish_output(temp,output)
        state.update(progress=100,message='快速无损导出完成',output=str(output))
    except Exception as e: state['message']=str(e)
    finally:
        if work: shutil.rmtree(work)
        state['running']=False

def keep_ranges(duration, cuts):
    if not math.isfinite(duration) or duration <= 0: raise ValueError('视频时长无效')
    if not cuts or len(cuts) > 100: raise ValueError('请添加 1–100 个删除区间')
    merged = []
    for pair in sorted((float(c[0]), float(c[1])) for c in cuts):
        a,b = pair
        if not all(map(math.isfinite,pair)) or not 0 <= a < b <= duration:
            raise ValueError('删除区间须满足：0 ≤ 开始 < 结束 ≤ 视频时长')
        if merged and a <= merged[-1][1]: merged[-1][1] = max(b,merged[-1][1])
        else: merged.append([a,b])
    keep=[]; cursor=0
    for a,b in merged:
        if a > cursor: keep.append((cursor,a))
        cursor=b
    if cursor < duration: keep.append((cursor,duration))
    if not keep: raise ValueError('不能删除整段视频，请至少保留一段内容')
    return keep

def probe(path):
    p = Path(path).expanduser().resolve()
    if not p.is_file(): raise ValueError('文件不存在：' + str(p))
    r = subprocess.run([PROBE, '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(p)], capture_output=True, text=True,encoding='utf-8',errors='replace')
    if r.returncode: raise ValueError('无法读取：' + p.name)
    d = json.loads(r.stdout)
    v = next((s for s in d['streams'] if s['codec_type'] == 'video'), None)
    if not v: raise ValueError('没有画面：' + p.name)
    raw_bitrate = str(v.get('bit_rate', ''))
    bitrate = int(raw_bitrate) if raw_bitrate.isdigit() and int(raw_bitrate)>0 else None
    audio=next((s for s in d['streams'] if s['codec_type']=='audio'),None)
    return dict(path=str(p), name=p.name, image=p.suffix.lower() in ['.png','.jpg','.jpeg','.webp','.bmp'], width=v['width'], height=v['height'], fps=v.get('avg_frame_rate','0/0'), duration=float(d.get('format',{}).get('duration',0)), start_time=float(d.get('format',{}).get('start_time',0)), audio=audio is not None, bitrate=bitrate, video_codec=v.get('codec_name'),pix_fmt=v.get('pix_fmt'),field_order=v.get('field_order'),audio_codec=audio.get('codec_name') if audio else None)

def output_bitrate(value, source):
    value=str(value).strip()
    if value == 'source':
        if not source.get('bitrate'): raise ValueError('无法读取原视频码率（或只有图片），请选择自定义码率')
        return str(source['bitrate'])
    try: bitrate=int(value)
    except (ValueError,TypeError): raise ValueError('请选择跟随原码率，或输入有效的数字码率')
    if not 100 <= bitrate <= 100000: raise ValueError('码率须为 100–100000 kbps')
    return f'{bitrate}k'

def execute(args, duration, base, fraction, log):
    with open(log, 'ab') as err:
        p = subprocess.Popen([FF, '-hide_banner', '-nostdin', '-loglevel', 'error', '-nostats', '-progress', 'pipe:1'] + args, stdout=subprocess.PIPE, stderr=err, text=True,encoding='utf-8',errors='replace')
        def stop():
            while p.poll() is None:
                if cancel.wait(.2):
                    p.terminate()
                    try: p.wait(timeout=5)
                    except subprocess.TimeoutExpired: p.kill()
                    return
        threading.Thread(target=stop, daemon=True).start()
        for line in p.stdout:
            if line.startswith('out_time_us='):
                try: state['progress'] = min(99, base + fraction * float(line.split('=')[1]) / 1e6 / max(duration,.1))
                except ValueError: pass
        p.wait()
        p.stdout.close()
        if cancel.is_set(): raise ValueError('已取消')
        if p.returncode:
            err.flush()
            raise ValueError('处理失败：' + log_error(log))

def render(cfg, items, output):
    work = None
    try:
        first = next((i for i in items if not i['image']), items[0])
        size = cfg.get('size','source')
        w,h = (first['width'],first['height']) if size=='source' else map(int, size.lower().split('x'))
        if w < 2 or h < 2 or w > 7680 or h > 7680 or w%2 or h%2: raise ValueError('宽高须为 2–7680 范围内的偶数')
        fps = cfg.get('fps','source')
        if fps=='source': fps=first['fps'] if first['fps']!='0/0' else '25'
        parts=fps.split('/'); rate=float(parts[0])/(float(parts[1]) if len(parts)==2 else 1)
        if not 1 <= rate <= 120: raise ValueError('帧率须为 1–120')
        bitrate=output_bitrate(cfg['bitrate'],first)
        codec=encoders.select(FF,cfg['codec'],f'{w}x{h}',fps,bitrate)
        durations=[float(i['seconds']) if i['image'] else i['duration'] for i in items]
        if any(d<=0 or d>86400 for d in durations): raise ValueError('片段时长无效')
        total=sum(durations)
        work=Path(tempfile.mkdtemp(prefix='.video-merge-',dir=output.parent))
        log=work/'export.log'
        done=0
        for n,(item,duration) in enumerate(zip(items,durations)):
            if cancel.is_set(): raise ValueError('已取消')
            state['message']=f'正在处理 {n+1}/{len(items)}：{item["name"]}'
            args=['-y']
            if item['image']: args += ['-loop','1','-framerate',fps]
            if 'start' in item: args += ['-ss',str(item['start'])]
            args += ['-i',item['path']]
            if not item['audio'] or item['image']: args += ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            audio='1:a:0' if not item['audio'] or item['image'] else '0:a:0'
            vf=f'setpts=PTS-STARTPTS,scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p'
            args += ['-map','0:v:0','-map',audio,'-vf',vf,'-af','asetpts=PTS-STARTPTS,aresample=48000,apad','-t',str(duration),'-c:v',codec,'-b:v',bitrate,'-pix_fmt',encoders.pixel_format(codec),'-video_track_timescale','90000']
            if codec in ('libx264','libx265'): args += ['-preset','veryfast']
            args += ['-tag:v','hvc1' if codec.startswith('hevc_') or codec=='libx265' else 'avc1','-c:a','aac','-b:a','128k','-ar','48000','-ac','2',str(work/f'{n}.mp4')]
            execute(args,duration,done/total*90,duration/total*90,log)
            done+=duration
        manifest=work/'list.txt'
        manifest.write_text(''.join(f"file '{n}.mp4'\n" for n in range(len(items))))
        state['message']='正在封装完整视频，请稍候'
        temp=work/'result.mp4'
        execute(['-y','-f','concat','-safe','0','-i',str(manifest),'-c','copy','-movflags','+faststart',str(temp)],total,90,9,log)
        if cancel.is_set(): raise ValueError('已取消')
        check=probe(temp)
        if abs(check['duration']-total)>max(2,len(items)*.15): raise ValueError('输出时长校验未通过，请尝试更换编码设置')
        # Hard link atomically refuses to overwrite an existing destination.
        publish_output(temp,output)
        state.update(progress=100,message='合并完成',output=str(output))
    except Exception as e: state['message']=str(e)
    finally:
        if work: shutil.rmtree(work)
        state['running']=False

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,data,status=200,kind='application/json'):
        body=data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',kind+'; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        parsed=urlparse(self.path)
        if parsed.path=='/media':
            query=parse_qs(parsed.query)
            if query.get('token') != [TOKEN]: return self.send({},403)
            path=media.get(query.get('id',[''])[0])
            if not path: return self.send({},404)
            try:
                size=path.stat().st_size; start=0; end=size-1
                requested=self.headers.get('Range')
                if requested:
                    unit,value=requested.split('=',1); left,right=value.split('-',1)
                    if unit!='bytes': raise ValueError()
                    if left: start=int(left); end=min(int(right),end) if right else end
                    else: start=max(0,size-int(right))
                    if start<0 or start>end or start>=size: raise ValueError()
                self.send_response(206 if requested else 200)
                self.send_header('Content-Type',mimetypes.guess_type(str(path))[0] or 'application/octet-stream')
                self.send_header('Accept-Ranges','bytes'); self.send_header('Content-Length',str(end-start+1))
                if requested: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.end_headers()
                with path.open('rb') as f:
                    f.seek(start); remaining=end-start+1
                    while remaining:
                        chunk=f.read(min(remaining,1024*1024))
                        if not chunk: break
                        self.wfile.write(chunk); remaining-=len(chunk)
            except (BrokenPipeError,ConnectionResetError): pass
            except (ValueError,OSError): self.send({},416)
        elif self.path in ['/','/trim']:
            self.send(workspace_page('trim' if self.path=='/trim' else 'merge'),kind='text/html')
        else: self.send({},404)
    def do_POST(self):
        if self.headers.get('X-Token')!=TOKEN: return self.send({'error':'请求无效'},403)
        try:
            data=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))))
            if self.path=='/status': return self.send(dict(state,version=VERSION))
            if self.path=='/fast-plan':
                plan=fast_plan(data['path'],data['cuts']); key=secrets.token_urlsafe(20)
                plans.clear(); plans[key]=plan
                return self.send(dict(plan=key,cuts=plan['cuts'],kept=plan['kept']))
            if self.path=='/cancel': cancel.set(); return self.send({})
            if self.path=='/encoders': return self.send(encoders.options(FF))
            if self.path=='/pick' and os.name=='nt':
                picker=ROOT/'windows'/'pick.ps1'
                r=subprocess.run(['powershell.exe','-NoProfile','-STA','-Command',picker.read_text(encoding='utf-8')],
                                 capture_output=True,encoding='utf-8',errors='replace')
                if r.returncode: raise ValueError('无法打开文件选择窗口，请输入文件路径')
                return self.send({'paths':r.stdout.splitlines()})
            if self.path=='/pick':
                script='set chosen to choose file with prompt "选择图片或视频（可多选）" with multiple selections allowed\nset resultText to ""\nrepeat with f in chosen\nset resultText to resultText & POSIX path of f & linefeed\nend repeat\nreturn resultText'
                r=subprocess.run(['osascript','-e',script],capture_output=True,text=True,encoding='utf-8',errors='replace')
                return self.send({'paths':r.stdout.strip().splitlines() if r.returncode==0 else []})
            if self.path=='/probe': return self.send({'items':[probe(p) for p in data['paths'] if p.strip()]})
            if self.path=='/preview':
                entry=probe(data['path'])
                if entry['image']: raise ValueError('请选择视频')
                entry['smart_unavailable']=smart_unavailable(entry)
                key=secrets.token_urlsafe(16); media[key]=Path(entry['path'])
                return self.send({'item':entry,'url':f'/media?id={key}&token={TOKEN}'})
            if self.path in ['/start','/trim-start','/fast-start','/smart-start']:
                with lock:
                    if state['running']: raise ValueError('已有任务在运行')
                    items=[]
                    plan=None
                    if self.path=='/fast-start':
                        plan=plans.get(data.get('plan'))
                        if not plan: raise ValueError('请重新分析快速裁剪切点')
                        stat=Path(plan['source']['path']).stat()
                        if [stat.st_size,stat.st_mtime_ns]!=plan['signature']: raise ValueError('源文件已变化，请重新分析')
                        items=[plan['source']]
                    elif self.path in ['/trim-start','/smart-start']:
                        source=probe(data['path'])
                        if source['image']: raise ValueError('请选择视频')
                        if self.path=='/smart-start':
                            reason=smart_unavailable(source)
                            if reason: raise ValueError(reason)
                        for a,b in keep_ranges(source['duration'],data['cuts']):
                            items.append(dict(source,start=a,duration=b-a))
                    else:
                        for item in data['items']:
                            entry=probe(item['path']); entry['seconds']=item.get('seconds',8); items.append(entry)
                    if not items: raise ValueError('请先添加素材')
                    output=Path(data['output']).expanduser().resolve()
                    if output.suffix.lower()!='.mp4' or not output.parent.is_dir(): raise ValueError('请选择存在的文件夹，并使用 .mp4 文件名')
                    if output.exists(): raise ValueError('输出文件已存在，请更换文件名')
                    cancel.clear(); state.update(running=True,progress=0,message='正在准备',output='',stats={})
                    if self.path=='/smart-start':
                        target=smart_render; args=(source,keep_ranges(source['duration'],data['cuts']),output)
                    else:
                        target=fast_render if plan else render; args=(plan,output) if plan else (data,items,output)
                    threading.Thread(target=target,args=args,daemon=True).start()
                return self.send({})
            self.send({},404)
        except Exception as e: self.send({'error':str(e)},400)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}'
    print('视频合并工具已启动：'+url+'\n关闭此窗口会停止服务。',flush=True)
    webbrowser.open(url)
    server.serve_forever()
