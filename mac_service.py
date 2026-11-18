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
        # The native launcher can stop the entire processing group on quit.
        os.setpgid(0,0)
        contents=Path(sys.executable).resolve().parents[2]
        app.ROOT=contents/'Resources'
        app.FF=str(contents/'Helpers/media/ffmpeg')
        app.PROBE=str(contents/'Helpers/media/ffprobe')
        app.SMART_PYTHON=Path(sys.executable)
        app.SMART_COMMAND=[sys.executable,'--worker']
        server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        server.serve_forever()
