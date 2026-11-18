"""Isolated, cancellable SmartCut worker. stdout is a small JSON event stream."""
import json
import sys
import time
from fractions import Fraction
from pathlib import Path


def emit(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


def run(job):
    from smartcut.media_container import MediaContainer
    from smartcut.media_utils import VideoExportMode, VideoExportQuality
    from smartcut.misc_data import AudioExportInfo, AudioExportSettings
    from smartcut import cut_video as engine
    from smartcut.cut_video import smart_cut, make_cut_segments, VideoSettings

    emit(progress=0, message='正在扫描帧与关键帧索引（不解码整个视频）')
    source = MediaContainer(job['path'])
    try:
        if not source.video_stream or source.video_stream.codec_context.name != 'h264':
            raise ValueError('智能模式目前仅支持 H.264 视频，请使用完整重编码模式')
        # Do not implicitly export subtitles or alternate audio tracks.
        source.subtitle_tracks = []
        kept = [(Fraction(str(a)), Fraction(str(b))) for a, b in job['kept']]
        # Upstream extends start=0 backwards by 10 seconds. That exposes hidden
        # MP4 edit-list preroll (e.g. -0.48s) and shifts the entire result.
        # In this isolated worker use exact visible boundaries instead. Extend
        # EOF by only the engine's sentinel epsilon when no excluded tail frames
        # exist, so an already complete final GOP can still be copied.
        def visible_times(ranges, media):
            result=[]
            last_frame=media.video_frame_times[-1]
            for a,b in ranges:
                end=b+media.start_time
                if b>=media.duration and last_frame<end:
                    end+=Fraction(1,10000)
                result.append((a+media.start_time,end))
            return result
        engine.make_adjusted_segment_times=visible_times
        segments = make_cut_segments(source, visible_times(kept, source))
        if not segments:
            raise ValueError('未找到可保留的画面')
        copy_seconds = sum(float(s.end_time-s.start_time) for s in segments if not s.require_recode)
        recode_seconds = sum(float(s.end_time-s.start_time) for s in segments if s.require_recode)
        stats = dict(copy_seconds=round(copy_seconds,3), recode_seconds=round(recode_seconds,3),
                     copy_gops=sum(not s.require_recode for s in segments),
                     recode_gops=sum(s.require_recode for s in segments))
        emit(progress=3, message=f'主体复制约 {copy_seconds:.1f} 秒；切口重编码约 {recode_seconds:.1f} 秒', stats=stats)

        class Progress:
            first = True
            last = 0

            def emit(self, value):
                if self.first:
                    self.first = False
                    self.total = max(value, 1)
                    return
                now = time.monotonic()
                if now-self.last < .25 and value < self.total:
                    return
                self.last = now
                emit(progress=3+87*min(value/self.total,1), message='正在复制主体并重编码切口附近的画面')

        audio = [AudioExportSettings(codec='passthru') if i == 0 else None
                 for i in range(len(source.audio_tracks))]
        result = smart_cut(source, kept, job['output'],
                           audio_export_info=AudioExportInfo(output_tracks=audio),
                           video_settings=VideoSettings(VideoExportMode.SMARTCUT, VideoExportQuality.NORMAL, 'copy'),
                           progress=Progress(), log_level='error')
        if result is not None:
            raise result
        emit(progress=90, message='智能裁剪完成，正在准备封装', stats=stats)
    finally:
        source.av_container.close()


if __name__ == '__main__':
    try:
        run(json.loads(Path(sys.argv[1]).read_text()))
    except Exception as exc:
        emit(error=str(exc) or type(exc).__name__)
        import traceback
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
