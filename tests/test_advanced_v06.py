"""Contract, failure isolation, CLI/API parity, and real optional media smoke tests."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PIL import Image
import pytest

from ppb.modular.prerequisites import office_problem
from ppb.advanced.runtime import tool_path
from ppb.advanced.evidence import Evidence
from ppb.advanced.http import server
from ppb.advanced.runtime import Resources, tool
from ppb.advanced.service import Workbench
from ppb.advanced.shows import Context, REGISTRY, Theme, compile_timeline
from ppb.advanced.speech import KokoroSpeech, VOICES, segments
from ppb.cli.app import main


def test_english_catalog_and_chunk_preservation():
    assert {p: sum(x.startswith(p) for x in VOICES) for p in ('af_', 'am_', 'bf_', 'bm_')} == {
        'af_': 11, 'am_': 9, 'bf_': 4, 'bm_': 4}
    text = 'A complete narration paragraph with ample words. ' * 200
    assert ' '.join(segments(text)) == text.strip()
    assert max(map(len, segments(text))) <= 185
    with pytest.raises(ValueError, match='English text only'):
        KokoroSpeech().generate('سلام', 'unused.wav')
    with pytest.raises(ValueError, match='American or British'):
        KokoroSpeech().generate('Hello', 'unused.wav', voice='jf_alpha')


def test_kokoro_real_optional(tmp_path):
    root = os.getenv('PPB_TEST_KOKORO_DIR')
    if not root:
        pytest.skip('PPB_TEST_KOKORO_DIR not configured')
    import numpy as np
    import wave
    engine = KokoroSpeech(root)
    for voice in ('af_heart', 'bm_fable'):
        out = tmp_path / (voice + '.wav')
        report = engine.generate('A local test of the narration pipeline.', out, voice=voice)
        with wave.open(str(out), 'rb') as audio:
            data = np.frombuffer(audio.readframes(audio.getnframes()), dtype='<i2')
            assert audio.getframerate() == 24000 and abs(data).max() > 500
        assert report['durationMs'] > 1000
    assert set(VOICES) <= set(engine._engine.get_voices())


def test_long_text_source_and_private_selection(tmp_path):
    source = tmp_path / 'long.md'
    with source.open('w', encoding='utf-8') as stream:
        for i in range(44000):
            stream.write(f'Background paragraph about unrelated material {i}.\n')
        stream.write('Redemption liquidity is essential in a funding shock.\n')
    evidence = Evidence(tmp_path / 'evidence.sqlite3')
    index = evidence.ingest(source, 'https://example.com/book')
    assert index['passages'] > 1000
    assert evidence.ingest(source, 'https://example.com/book')['reused']
    result = evidence.find('redemption liquidity', 1)[0]
    assert '44001' in result['locator'] and result['uri'].endswith('/book')
    evidence.save('Local research', 'funding', [result['passageId']], 'not slide content')
    assert evidence.sections()[0]['visibility'] == 'research-only'
    with pytest.raises(ValueError, match='Unknown passage'):
        evidence.save('Invalid', 'test', [9999999])
    assert len(evidence.sections()) == 1


def test_empty_evidence_rolls_back(tmp_path):
    source = tmp_path / 'blank.txt'; source.touch()
    evidence = Evidence(tmp_path / 'db.sqlite3')
    with pytest.raises(ValueError, match='No searchable text'):
        evidence.ingest(source)
    source.write_text('an actual result', encoding='utf-8')
    assert len(evidence.find('actual')) == 0


def show(plugin='terminal', start=200, end=1600, data=None):
    return {'plugin':plugin,'startMs':start,'endMs':end,'transition':'fade','transitionMs':150,
            'data':data or {'title':'Demo','cues':[{'atMs':0,'text':'inspect data'},{'atMs':550,'text':'return'}]}}


def test_timed_plugins_restore_and_reject(tmp_path):
    base = Image.new('RGB', (450, 220), '#f3f3f3')
    context = Context(base.size, tmp_path, Theme())
    base.save(tmp_path/'photo.png')
    events = {
        'terminal': None, 'tv': None, 'turntable': None, 'blackboard': None,
        'globe': {'earth':'photo.png','region':'photo.png','label':'Region'},
        'album': {'photos':[{'asset':'photo.png','caption':'Local evidence'}]},
        'chart-zoom': {'labels':['Input','Output'],'values':[4,6],'units':'minutes','focus':1,'explanation':'A detail.'},
    }
    assert events.keys() == REGISTRY.keys()
    for name, data in events.items():
        frame = compile_timeline({'schemaVersion':1,'events':[show(name,data=data)]}, context, 2400)
        assert frame(0, base) is base and frame(1600, base) is base
        assert frame(900, base).tobytes() == frame(900, base).tobytes() != base.tobytes()
    for seq in ([show(),show(start=1000)], [show(end=2400)], [show(plugin='unknown')],
                [show('album', data={'photos':[{'asset':'../outside.png','caption':'escape'}]})]):
        with pytest.raises(ValueError):
            compile_timeline({'schemaVersion':1,'events':seq}, context, 2400)


def test_resource_queue_saturation():
    go = Event(); resources = Resources(workers=1, queue=1)
    try:
        running = resources.submit(go.wait, 4)
        queued = resources.submit(lambda: 7)
        with pytest.raises(RuntimeError, match='queue full'):
            resources.submit(lambda: None)
        go.set()
        assert running.result(3) and queued.result(3) == 7
    finally:
        go.set(); resources.close()


def test_http_and_cli_registry(capsys, tmp_path):
    assert main(['voice','list']) == 0
    assert len(json.loads(capsys.readouterr().out)) == 28
    wb = Workbench()
    try:
        assert 'project-command' in wb.describe()['operations']
        new = str(tmp_path / 'new')
        assert wb.run('project-command', {'arguments':[new,'create']})['root'] == new
        token = 'z' * 32
        with server(wb, 0, token) as http, ThreadPoolExecutor() as pool:
            listener = pool.submit(http.serve_forever)
            root = f'http://127.0.0.1:{http.server_port}'
            try:
                with pytest.raises(HTTPError, match='401'):
                    urlopen(root+'/v1/capabilities', timeout=5)
                heads = {'Authorization':'Bearer '+token,'Content-Type':'application/json'}
                request = Request(root+'/v1/jobs', headers=heads,
                                  data=b'{"action":"voice-list","args":{}}')
                with urlopen(request, timeout=5) as result:
                    assert result.status == 202
                    key = json.load(result)['jobId']
                with urlopen(Request(root+'/v1/jobs/'+key, headers=heads), timeout=5) as result:
                    assert len(json.load(result)['result']) == 28
            finally:
                http.shutdown(); listener.result(5)
    finally:
        wb.close()


def test_media_best_effort_and_native_timing(tmp_path):
    pytest.importorskip('pypdfium2')
    if not all(tool_path(x) for x in ('ffmpeg','ffprobe')) or office_problem():
        pytest.skip('requires FFmpeg and LibreOffice')
    template = Path('templates/Template.pptx')
    if not template.is_file():
        pytest.skip('private template missing')
    source = tmp_path / 'in.json'
    from ppb.serialization.readers import read
    data = read(Path('examples/basic.xml')).to_dict()
    slides = data['presentation']['sections'][0]['slides']
    slides[0].update(heading='Review current options',attributes={'temporaryShows':{'schemaVersion':1,'events':[show()]}})
    slides[1].update(heading='Choose a pilot',attributes={'temporaryShows':{'schemaVersion':1,'events':[show('bad')]}})
    source.write_text(json.dumps(data), encoding='utf-8')
    audio = tmp_path / f"{slides[0]['id']}.mp3"
    tool('ffmpeg','-v','error','-y','-f','lavfi','-i','sine=f=440:d=2','-threads','2','-codec:a','libmp3lame',audio)
    pptx = tmp_path/'deck.pptx'; mp4 = tmp_path/'deck.mp4'
    wb = Workbench()
    try:
        out = wb.render(source, template, tmp_path, pptx=pptx, mp4=mp4, voice_dir=tmp_path,
                        fps=12, width=480, default_ms=1900)
    finally:
        wb.close()
    assert out['status'] == 'completed_with_errors'
    assert any(row['stage']=='temporary-show' for row in out['issues'])
    assert sum(row['temporaryShows'] for row in out['pages']) == 1
    assert sum(row['speech'] for row in out['pages']) == 1
    with ZipFile(pptx) as archive:
        slides_xml = b'\n'.join(archive.read(n) for n in archive.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml'))
        assert b'<p:video' in slides_xml and b'<p:audio' in slides_xml and b'delay="0"' in slides_xml
        assert b'PPB REVIEW' in slides_xml
    result = json.loads(tool('ffprobe','-v','error','-show_entries','stream=codec_type','-of','json',mp4))
    assert {x['codec_type'] for x in result['streams']} == {'audio','video'}
