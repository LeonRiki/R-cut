import os
import sys
import json
from pathlib import Path

if __name__ == '__main__':
    if sys.argv[1:] and sys.argv[1]=='--worker':
        import smart_worker
        smart_worker.run(json.loads(Path(sys.argv[2]).read_text()))
    else:
        import app
        if os.name == 'nt':
            app.ROOT=Path(sys.executable).resolve().parents[1]
            app.FF=str(app.ROOT/'ffmpeg.exe')
            app.PROBE=str(app.ROOT/'ffprobe.exe')
        else:
            os.setpgid(0,0)
            contents=Path(sys.executable).resolve().parents[2]
            app.ROOT=contents/'Resources'
            app.FF=str(contents/'Helpers/media/ffmpeg')
            app.PROBE=str(contents/'Helpers/media/ffprobe')
        app.SMART_PYTHON=Path(sys.executable)
        app.SMART_COMMAND=[sys.executable,'--worker']
        server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        url=f'http://127.0.0.1:{server.server_port}/'
        print(url,flush=True)
        if sys.argv[1:] == ['--browser']:
            import webbrowser
            print('R-cut 网页版已启动。使用期间请保留此窗口，导出完成后关闭窗口即可停止服务。',flush=True)
            webbrowser.open(url)
        server.serve_forever()
