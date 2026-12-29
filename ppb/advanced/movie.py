"""Use the same bounded body frames for narrated MP4 and native PPTX media."""
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile

from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn

from ppb.advanced.runtime import atomic_output, tool
from ppb.advanced.shows import Context, Theme, compile_timeline
from ppb.rendering.audio import embed_mp3


def duration_ms(path):
    info = json.loads(tool('ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type', '-of', 'json', path, timeout=20))
    seconds = float(info.get('format', {}).get('duration', 0))
    if not math.isfinite(seconds) or not 0 < seconds <= 120 or not any(
            row['codec_type'] == 'audio' for row in info.get('streams', [])):
        raise ValueError(f'Use an audio recording of at most 120 seconds: {path}')
    return math.ceil(seconds*1000)


def roles(doc):
    """The base renderer's order, including generated non-content pages."""
    if doc.opening.get('enabled', True):
        yield '@cover', None
    if len(doc.sections) > 1:
        yield '@index', None
    for section in doc.sections:
        yield '@section:' + section.id, None
        for slide in section.slides:
            yield slide.id, slide
    if doc.references:
        yield '@references', None
    if doc.closing.get('enabled', True):
        yield '@final', None


def _rect(slide, deck, size):
    shape = slide.slide_layout.placeholders.get(14)
    if shape is None:
        raise ValueError('Template has no body placeholder 14')
    w, h = size
    left, top, right, bottom = [round(x) for x in (shape.left*w/deck.slide_width, shape.top*h/deck.slide_height,
        (shape.left+shape.width)*w/deck.slide_width, (shape.top+shape.height)*h/deck.slide_height)]
    if not (0 <= left < right <= w and 0 <= top < bottom <= h):
        raise ValueError('Body placeholder exceeds the slide bounds')
    right -= (right-left) % 2
    bottom -= (bottom-top) % 2
    if right-left < 120 or bottom-top < 60:
        raise ValueError('Body placeholder is too small for a timed show')
    return shape, (left, top, right, bottom)


def _video_args(fps):
    return ('-threads', '2', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21',
            '-pix_fmt', 'yuv420p', '-r', str(fps))


def _clip(path, base, paint, duration, fps):
    binary = shutil.which('ffmpeg')
    if not binary:
        raise RuntimeError('Install FFmpeg and put it on PATH')
    args = [binary, '-v', 'error', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24',
            '-video_size', f'{base.width}x{base.height}', '-framerate', str(fps), '-i', 'pipe:0',
            '-an', *_video_args(fps), str(path)]
    encoded_frames = math.ceil(duration*fps/1000)
    with TemporaryFile() as errors, subprocess.Popen(args, stdin=subprocess.PIPE, stderr=errors) as proc:
        try:
            for i in range(encoded_frames):
                proc.stdin.write(paint(round(i*1000/fps), base).tobytes())
            proc.stdin.close()
            code = proc.wait(timeout=90)
        except BrokenPipeError:
            code = proc.wait(timeout=10)
        except BaseException:
            proc.kill()
            raise
        if code:
            errors.seek(0)
            raise RuntimeError('FFmpeg overlay: ' + errors.read().decode(errors='replace')[-1400:])


def _embed_show(slide, overlay, body_shape, poster):
    stream = BytesIO()
    poster.save(stream, format='PNG')
    stream.seek(0)
    movie = slide.shapes.add_movie(str(overlay), body_shape.left, body_shape.top,
                                   body_shape.width, body_shape.height, stream, 'video/mp4')
    node = next(n for n in slide._element.xpath('.//p:video')
                if n.xpath('.//p:spTgt')[0].get('spid') == str(movie.shape_id))
    node.xpath('.//p:cond')[0].set('delay', '0')
    node.find(qn('p:cMediaNode')).set('showWhenStopped', '0')


def _segment(tmp, frame, track, target, duration, fps, overlay, bbox):
    filters = []
    args = ['-v', 'error', '-y', '-filter_threads', '1', '-filter_complex_threads', '1',
            '-loop', '1', '-framerate', str(fps), '-i', frame]
    if overlay:
        args += ['-i', overlay]
        filters = ['-filter_complex', f'[0:v][1:v]overlay={bbox[0]}:{bbox[1]}:eof_action=pass[v]', '-map', '[v]']
    if track:
        args += ['-i', track]
    else:
        args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono']
    if not overlay:
        filters = ['-map', '0:v:0']
    audio_index = 2 if overlay else 1
    length = math.ceil(duration*fps/1000)/fps
    tool('ffmpeg', *args, *filters, '-map', f'{audio_index}:a:0', '-af', 'volume=0.84,apad',
         '-t', f'{length:.6f}', *_video_args(fps), '-c:a', 'aac', '-ar', '48000', '-ac', '1', '-b:a', '112k', target)


def media_outputs(doc, base_pptx, base_pdf, tracks, assets, *, pptx=None, mp4=None, fps=24,
                  width=1280, default_ms=3600, best_effort=False, theme=None, skip_show_ids=()):
    """Build from a media-free PDF so static slides and underlying content match the template.

    Returns per-page timings and show diagnostics; structural/PDF errors remain fatal.
    """
    if not pptx and not mp4:
        raise ValueError('Request PPTX, MP4 or both')
    if type(fps) is not int or fps not in (12, 24, 30) or type(width) is not int or not 480 <= width <= 1920 or width % 2:
        raise ValueError('Use 12, 24 or 30 FPS and an even width from 480 to 1920')
    if not 1000 <= default_ms <= 120000:
        raise ValueError('Default duration must be 1–120 seconds')
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError('Install the media extra: pip install ".[media]"') from exc
    import copy
    deck = Presentation(base_pptx)
    bindings = list(roles(doc))
    if len(deck.slides) != len(bindings) or len({key for key, _ in bindings}) != len(bindings) or set(tracks)-{k for k, _ in bindings}:
        raise ValueError('Slide identity differs from the physical slides or audio plan')
    height = max(2, round(width * deck.slide_height / deck.slide_width / 2)*2)
    if height > 1920:
        raise ValueError('Resulting frame height exceeds 1920; choose a smaller width')
    size = width, height
    pages, issues = [], []
    with TemporaryDirectory(prefix='ppb-video-') as folder, pdfium.PdfDocument(base_pdf) as pdf:
        tmp = Path(folder)
        if len(pdf) != len(bindings):
            raise ValueError('Static PDF page count differs from the deck')
        for i, (key, semantic) in enumerate(bindings):
            slide = deck.slides[i]
            track = tracks.get(key)
            overlay, bbox = None, None
            raw = semantic.attributes.get('temporaryShows') if semantic and key not in skip_show_ids else None
            track_ms = duration_ms(track) if track else None
            duration = track_ms + 550 if track_ms else default_ms
            if not semantic and key == '@final':
                duration = max(duration, 3000)
            if mp4 or raw is not None:
                page = pdf[i]
                bitmap = page.render(scale=width/page.get_width())
                try:
                    image = bitmap.to_pil().convert('RGB').resize(size, Image.Resampling.LANCZOS)
                finally:
                    bitmap.close()
                    page.close()
            if raw is not None:
                shapes_before = set(slide.shapes._spTree)
                rels_before = set(slide.part.rels)
                timing = slide._element.find(qn('p:timing'))
                timing_before = copy.deepcopy(timing) if timing is not None else None
                try:
                    if (semantic.layout_key or 'single_column') != 'single_column':
                        raise ValueError('Temporary shows require a single-column body layout')
                    shape, bbox = _rect(slide, deck, size)
                    poster = image.crop(bbox)
                    plan = compile_timeline(raw, Context(poster.size, Path(assets), theme or Theme()), track_ms or duration)
                    overlay = tmp / f'overlay_{i:03}.mp4'
                    _clip(overlay, poster, plan, duration, fps)
                    if pptx:
                        _embed_show(slide, overlay, shape, poster)
                except Exception as exc:
                    if not best_effort:
                        raise ValueError(f'{key}: {exc}') from exc
                    for item in list(slide.shapes._spTree):
                        if item not in shapes_before:
                            slide.shapes._spTree.remove(item)
                    for rel in set(slide.part.rels)-rels_before:
                        slide.part.drop_rel(rel)
                    changed = slide._element.find(qn('p:timing'))
                    if changed is not None:
                        slide._element.remove(changed)
                    if timing_before is not None:
                        slide._element.append(timing_before)
                    issue = {'severity': 'error', 'stage': 'temporary-show', 'slideId': key,
                             'slideNumber': i+1, 'message': str(exc)}
                    issues.append(issue)
                    if pptx:
                        from ppb.rendering.pptx_renderer import _flag
                        _flag(slide, deck.slide_height, [issue])
                    overlay = None
            if pptx and track:
                embed_mp3(slide, track)
            if mp4:
                still = tmp / 'base.png'
                image.save(still)
                _segment(tmp, still, track, tmp / f'part_{i:03}.mp4', duration, fps, overlay, bbox)
            if overlay:
                overlay.unlink()
            pages.append({'slideId': key, 'slideNumber': i+1, 'durationMs': duration,
                          'videoDurationMs': round(math.ceil(duration*fps/1000)*1000/fps),
                          'speech': bool(track), 'temporaryShows': bool(overlay)})
        if pptx:
            with atomic_output(pptx) as candidate:
                deck.save(candidate)
                Presentation(candidate)
        if mp4:
            entries = tmp / 'entries.txt'
            entries.write_text(''.join(f"file 'part_{i:03}.mp4'\n" for i in range(len(pages))), encoding='ascii')
            with atomic_output(mp4) as candidate:
                tool('ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', entries,
                     '-c', 'copy', '-movflags', '+faststart', candidate)
    return {'pages': pages, 'issues': issues, 'fps': fps, 'size': list(size)}
