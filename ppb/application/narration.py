"""Bilingual scripts and local FFmpeg audio exchange. No API calls or credentials."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from ppb.advanced.runtime import missing_tool, tool_path
from ppb.storage.project import _id

LIMIT = 4950
NUMBERS = re.compile(r'\bslide\s*(?:number\s*)?#?\s*\d+|\b\d+(?:st|nd|rd|th)\s+slide\b|\bslide\s+(?:one|two|three|four|five|six|seven|eight|nine|ten)\b|اسلاید\s*(?:شماره[ٔ‌ ]*)?(?:\d+|اول|دوم|سوم|چهارم|پنجم|ششم|هفتم|هشتم|نهم|دهم)(?!\w)', re.I)


def language(lang):
    if lang not in ('en', 'fa'):
        raise ValueError('Use en or fa')
    return lang


def check_script(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Speech text is required')
    if NUMBERS.search(text):
        raise ValueError('Remove explicit slide numbers from speech; use relative references')
    return text.strip()


def scripts(project, lang):
    """Read in presentation order, with legacy canonical English as a fallback."""
    language(lang)
    with project.connect() as cx:
        rows = dict(cx.execute('SELECT slide_id,text FROM speech WHERE lang=?', (lang,)))
    return [{'slideId': slide['id'], 'text': rows.get(slide['id']) or (slide.get('presenterScript') if lang == 'en' else None)}
            for slide in project.slides()]


def import_scripts(project, lang, payload):
    """Import a whole speaker script already mapped to the stable slide IDs."""
    language(lang)
    if not isinstance(payload, dict) or not isinstance(payload.get('slides'), list) or not payload['slides'] or not all(isinstance(row, dict) for row in payload['slides']):
        raise ValueError('Expected JSON with a nonempty slides array')
    if payload.get('language', lang) != lang:
        raise ValueError('Response language metadata does not match import target')
    rows = payload['slides']
    pairs = [(row['slideId'], check_script(row['text'])) for row in rows]
    if len({sid for sid, _ in pairs}) != len(pairs):
        raise ValueError('Response has duplicate slide IDs')
    with project.connect() as cx:
        cx.execute('BEGIN IMMEDIATE')
        known = {s['id'] for sec in project._load(cx)['presentation']['sections'] for s in sec['slides']}
        if any(sid not in known for sid, _ in pairs):
            raise ValueError('Response contains unknown slide IDs')
        cx.executemany('INSERT OR REPLACE INTO speech VALUES (?,?,?)', ((sid, lang, text) for sid, text in pairs))
    return len(pairs)


def whole_speech_prompt(project, source_language, text, translation=False):
    """Return an offline prompt; never send project/script material automatically."""
    language(source_language)
    if not text.strip():
        raise ValueError('Paste a whole speech or supply a text file')
    if translation and source_language != 'fa':
        raise ValueError('The English translation action expects Persian source text')
    target = 'en' if translation else source_language
    outline = [{k: s.get(k) for k in ('id','title','heading')} for s in project.slides()]
    if not outline:
        raise ValueError('Add slides before asking to map a whole speech')
    task = 'Translate the whole Persian speech naturally into English and map it' if translation else 'Map the whole speech without translating it'
    skeleton = {'language': target, 'slides': [{'slideId': s['id'], 'text': ''} for s in outline]}
    return (f'{task} to the supplied slide IDs. Preserve facts, tone and paragraph breaks. '
            'Use the headings to decide boundaries. Do not invent facts or use absolute slide numbers in spoken text. '
            'Relative phrases such as "on this slide" are fine. Use each assigned stable ID once; '
            'omit slides without matching speech. Return only valid JSON, no code fences.\n'
            f'Example response keys: {json.dumps(skeleton, ensure_ascii=False)}\n'
            f'Outline: {json.dumps(outline, ensure_ascii=False)}\n'
            f'Source speech:\n{text.strip()}\n')


def chunk_scripts(rows, limit=LIMIT):
    """Greedy whole-slide packing. Split oversized slides only at paragraph breaks."""
    if not 1 <= limit <= LIMIT:
        raise ValueError(f'Chunk limit must be between 1 and {LIMIT}')
    chunks, pieces, ids = [], [], []
    def flush():
        if pieces:
            idx = len(chunks) + 1
            text = '\n\n'.join(pieces)
            chunks.append({'filename': f'part_{idx:03}.mp3', 'text': text, 'slideIds': list(dict.fromkeys(ids))})
            pieces.clear(); ids.clear()
    for row in rows:
        if not row['text']:
            continue
        text = check_script(row['text'])
        if len(text) > limit:
            flush()
            parts = re.split(r'\n[ \t]*\n+', text)
            if any(len(part) > limit for part in parts):
                raise ValueError(f"{row['slideId']}: a paragraph exceeds {limit} characters; add a paragraph break")
        else:
            parts = [text]
        for part in parts:
            if len('\n\n'.join([*pieces, part])) > limit:
                flush()
            pieces.append(part); ids.append(row['slideId'])
    flush()
    return chunks


def export_exchange(project, lang, output, limit=LIMIT):
    """Write plain scripts plus a manifest for a user or future VoiceGen adapter."""
    rows = scripts(project, lang)
    chunks = chunk_scripts(rows, limit)
    if not chunks:
        raise ValueError(f'No {lang} scripts have been stored')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for chunk in chunks:
        (output / Path(chunk['filename']).with_suffix('.txt')).write_text(chunk['text'], encoding='utf-8')
    manifest = {'language': lang, 'characterLimit': limit, 'chunks': chunks,
                'missingSlideIds': [row['slideId'] for row in rows if not row['text']]}
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def _run(program, *args):
    if not (binary := tool_path(program)):
        raise ValueError(missing_tool(program))
    result = subprocess.run([binary, *map(str, args)], capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise ValueError(f'{program}: {result.stderr.strip()[-800:]}')
    return result.stdout


def duration_ms(path):
    metadata = json.loads(_run('ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name,codec_type:format=duration', '-of', 'json', path))
    if not any(x.get('codec_type') == 'audio' and x.get('codec_name') == 'mp3' for x in metadata.get('streams', [])):
        raise ValueError(f'Expected MP3 audio: {path}')
    duration = round(float(metadata['format']['duration']) * 1000)
    if duration <= 0:
        raise ValueError('Empty MP3 duration')
    return duration


def _digest(filename):
    digest = hashlib.sha256()
    with Path(filename).open('rb') as file:
        for block in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def import_recording(project, recording_id, lang, filename):
    _id(recording_id); language(lang)
    filename = Path(filename).resolve()
    length = duration_ms(filename)
    with project.connect() as cx:
        cx.execute('BEGIN IMMEDIATE')
        if cx.execute('SELECT 1 FROM recording WHERE id=?', (recording_id,)).fetchone():
            raise ValueError(f'Recording ID is already in use: {recording_id}')
        dest = project.root / 'media' / (_digest(filename) + '.mp3')
        if not dest.exists():
            shutil.copyfile(filename, dest)
        cx.execute('INSERT INTO recording VALUES (?,?,?,?)', (recording_id, lang, dest.relative_to(project.root).as_posix(), length))
    return {'id': recording_id, 'language': lang, 'durationMs': length}


def recordings(project):
    with project.connect() as cx:
        return [dict(row) for row in cx.execute('SELECT * FROM recording ORDER BY lang,id')]


def assignments(project):
    with project.connect() as cx:
        return [dict(row) for row in cx.execute('SELECT * FROM assignment ORDER BY lang,slide_id')]


def scan_slide_recordings(project, lang, directory):
    """Manual VoiceGen folder handshake: <stable-slide-id>.mp3; safe to rescan."""
    language(lang)
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError('Choose an existing MP3 directory')
    known = {row['id'] for row in recordings(project)}
    result = {'assigned': [], 'missing': [], 'errors': []}
    for slide in project.slides():
        sid = _id(slide['id'])
        path = directory / f'{sid}.mp3'
        if not path.is_file():
            result['missing'].append(sid)
            continue
        try:
            rid = 'scan_' + hashlib.sha256(f'{lang}/{sid}/'.encode() + bytes.fromhex(_digest(path))).hexdigest()[:24]
            if rid not in known:
                import_recording(project, rid, lang, path)
            assign(project, sid, lang, rid)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            result['errors'].append({'slideId': sid, 'message': str(exc)})
        else:
            result['assigned'].append(sid)
    return result


def join_parts(project, recording_id, manifest_file, audio_directory):
    """Join returned MP3s in manifest order, re-encoding once for consistent playback."""
    manifest = json.loads(Path(manifest_file).read_text(encoding='utf-8'))
    chunks = manifest['chunks']
    if not chunks:
        raise ValueError('Manifest has no chunks')
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for index, chunk in enumerate(chunks, 1):
            expected = f'part_{index:03}.mp3'
            if chunk['filename'] != expected:
                raise ValueError(f'Unexpected manifest filename at position {index}; expected {expected}')
            source = Path(audio_directory) / expected
            duration_ms(source)
            _run('ffmpeg', '-y', '-v', 'error', '-i', source, '-vn', '-ac', 1, '-ar', 44100, root / f'{index}.wav')
        playlist = root / 'order.txt'
        playlist.write_text(''.join(f"file '{i}.wav'\n" for i in range(1, len(chunks)+1)), encoding='ascii')
        output = root / 'joined.mp3'
        _run('ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', 1, '-i', playlist, '-codec:a', 'libmp3lame', output)
        return import_recording(project, recording_id, manifest['language'], output)


def assign(project, slide_id, lang, recording_id, start_ms=0, end_ms=None):
    """Store a half-open [start,end) millisecond range or the whole recording."""
    language(lang)
    with project.connect() as cx:
        cx.execute('BEGIN IMMEDIATE')
        if not any(s['id'] == slide_id for sec in project._load(cx)['presentation']['sections'] for s in sec['slides']):
            raise ValueError(f'Unknown slide: {slide_id}')
        row = cx.execute('SELECT * FROM recording WHERE id=? AND lang=?', (recording_id, lang)).fetchone()
        if not row:
            raise ValueError('Choose a recording in the assignment language')
        duration = row['duration_ms']
        end_ms = duration if end_ms is None else end_ms
        if not isinstance(start_ms, int) or not isinstance(end_ms, int) or not 0 <= start_ms < end_ms <= duration:
            raise ValueError(f'Range must satisfy 0 <= start < end <= {duration} milliseconds')
        cx.execute('INSERT OR REPLACE INTO assignment VALUES (?,?,?,?,?)', (slide_id, lang, recording_id, start_ms, end_ms))
    return {'slideId': slide_id, 'language': lang, 'recordingId': recording_id, 'startMs': start_ms, 'endMs': end_ms}


def unassign(project, slide_id, lang):
    with project.connect() as cx:
        return bool(cx.execute('DELETE FROM assignment WHERE slide_id=? AND lang=?', (slide_id, language(lang))).rowcount)


def audition(project, recording_id, start_ms=0, end_ms=None):
    """Start an optional local player process. The desktop retains it for Stop."""
    row = next((x for x in recordings(project) if x['id'] == recording_id), None)
    if row is None:
        raise ValueError(f'Unknown recording: {recording_id}')
    end = row['duration_ms'] if end_ms is None else end_ms
    if not 0 <= start_ms < end <= row['duration_ms']:
        raise ValueError('Audition requires a range within the recording duration')
    if not (binary := tool_path('ffplay')):
        raise ValueError(missing_tool('ffplay'))
    return subprocess.Popen([binary, '-loglevel', 'error', '-nodisp', '-autoexit', '-ss', str(start_ms/1000),
                             '-t', str((end-start_ms)/1000), str(project.root / row['path'])])


def render_clip(project, assignment, recording, dest):
    original = project.root / recording['path']
    start, end = assignment['start_ms'], assignment['end_ms']
    if start == 0 and end == recording['duration_ms']:
        duration_ms(original)
        return original
    _run('ffmpeg', '-y', '-v', 'error', '-ss', start / 1000, '-i', original, '-t', (end-start) / 1000,
         '-vn', '-codec:a', 'libmp3lame', dest)
    duration_ms(dest)
    return dest
