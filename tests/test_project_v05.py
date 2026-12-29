"""Persistence, CLI interoperability, bilingual media and verified template integration."""
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest
from pptx import Presentation

from ppb.advanced.runtime import tool_path
from ppb.application import narration as voice
from ppb.application.build import export, read_for_export
from ppb.application.project_build import build_project
from ppb.cli.app import main
from ppb.rendering.curated import CATALOG, DECK, inspect_catalog, walk
from ppb.serialization.readers import read
from ppb.storage.project import Project

TEMPLATE = Path('templates/Template.pptx')
SOURCE = Path('examples/curated.demo.json')
ASSETS = Path('uploads')


def make_project(tmp_path):
    project = Project.create(tmp_path / 'author', source=SOURCE)
    project.edit('template', 'add', 'base', {'path': str(TEMPLATE)})
    return project


def test_cli_lifecycle(tmp_path, capsys):
    path = str(tmp_path / 'cli')
    assert main(['project', path, 'create', '--title', 'Release']) == 0
    patch = tmp_path / 'update.json'; patch.write_text('{"title":"Launch"}')
    assert main(['project', path, 'section', 'add', 'milestones', '--json-file', str(patch)]) == 0
    assert main(['project', path, 'slide', 'add', 'pilot', '--section', 'milestones', '--json-file', str(patch)]) == 0
    patch.write_text('{"heading":"Pilot Launch"}')
    args = ['project', path, 'slide', 'edit', 'pilot', '--section', 'milestones', '--json-file', str(patch)]
    assert main(args) == 0
    assert Project(path).slides()[0]['heading'] == 'Pilot Launch'
    assert Project(path).slides()[0]['id'] == 'pilot'
    assert main(['project', path, 'fields', 'slide']) == 0
    assert 'referenceIds' in capsys.readouterr().out
    assert main(['project', path, 'slide', 'delete', 'pilot', '--section', 'milestones']) == 0
    assert Project(path).slides() == []


def test_project_theme_and_bilingual_speech(tmp_path):
    p = make_project(tmp_path)
    p.edit('theme', 'add', 'steel', {'dark_color': '222222'})
    p.edit('theme', 'edit', 'steel', {'fonts': {'title': 'Cambria'}})
    assert p.list('theme')[0]['dark_color'] == '222222'
    p.edit('theme', 'delete', 'steel')
    p.edit('template', 'edit', 'base', {'path': str(TEMPLATE)})
    assert p.list('template')[0]['path'] == 'templates/base.pptx'
    english = {'slides': [{'slideId': 'curated_1', 'text': 'On this slide we describe deployment.'}]}
    persian = {'language': 'fa', 'slides': [{'slideId': 'curated_1', 'text': 'در این اسلاید مراحل را توضیح می‌دهیم.'}]}
    assert voice.import_scripts(p, 'en', english) == 1
    assert voice.import_scripts(p, 'fa', persian) == 1
    assert voice.scripts(Project(p.root), 'fa')[0]['text'] == persian['slides'][0]['text']
    assert 'Translate the whole Persian speech' in voice.whole_speech_prompt(p, 'fa', 'متن فارسی', True)
    for invalid in ('Slide 4 is important', 'اسلاید شماره ۴ مهم است', 'اسلاید چهارم مهم است'):
        with pytest.raises(ValueError, match='explicit slide numbers'): voice.check_script(invalid)
    with pytest.raises(ValueError, match='language'): voice.import_scripts(p, 'en', persian)
    p.edit('section','delete',p.list('section')[0]['id'])
    assert not voice.scripts(p,'fa')


def test_chunking_respects_whole_slides_paragraphs_and_limit(tmp_path):
    data = [{'slideId': str(i), 'text': t} for i, t in enumerate(('آ' * 3000, 'ب' * 2000, 'ج' * 3000 + '\n\n' + 'د' * 2500, 'م' * 1200))]
    result = voice.chunk_scripts(data)
    assert [r['slideIds'] for r in result] == [['0'], ['1'], ['2'], ['2', '3']]
    assert all(len(chunk['text']) <= 4950 for chunk in result)
    assert result[-1]['filename'] == 'part_004.mp3'
    with pytest.raises(ValueError, match='paragraph exceeds'):
        voice.chunk_scripts([{'slideId': 'a', 'text': 'ش'*4951}])


def test_recovery_keeps_order_flags_and_original_template(tmp_path):
    source = read(SOURCE).to_dict(); slides = source['presentation']['sections'][0]['slides']
    slides[0]['content'][0]['type'] = 'not_supported'
    slides[1]['layoutKey'] = 'missing_layout'
    input_file = tmp_path / 'broken.json'; input_file.write_text(json.dumps(source))
    out = tmp_path / 'review.pptx'
    assert main(['build', str(input_file), '--best-effort', '-o', str(out)]) == 2
    report = json.loads(out.with_suffix('.diagnostics.json').read_text())
    assert {'parse', 'validate', 'render'} <= {x['stage'] for x in report['issues']}
    assert {3, 4, 5} <= {x.get('slideNumber') for x in report['issues']}
    deck = Presentation(out)
    assert len(deck.slides) == 6
    assert 'PPB REVIEW' in ' '.join(s.text for s in deck.slides[2].shapes if s.has_text_frame)
    assert 'PPB diagnostics' in deck.slides[3].notes_slide.notes_text_frame.text


@pytest.mark.skipif(not all((ASSETS / f).exists() for f in (CATALOG, DECK)), reason='Private curated assets not supplied')
def test_curated_editable_slots_and_theme(tmp_path):
    rows = inspect_catalog(ASSETS)
    assert len(rows) == 50 and sum(row['reviewed'] for row in rows) == 3
    output = tmp_path / 'curated.pptx'
    result = export(read(SOURCE), TEMPLATE, output, curated_dir=ASSETS)
    assert result['issues'] == []
    p = Presentation(output)
    for index, variant in enumerate(('PROCESS_04ITEM_S029_V1', 'TIMELINE_04ITEM_S167_V1', 'GENERAL_03ITEM_S126_V1'), 2):
        shapes = list(walk(p.slides[index].shapes))
        assert any(s.name == variant for s in shapes)
        texts = ' '.join(s.text for s in shapes if s.has_text_frame)
        assert 'sample text' not in texts.lower() and 'TITLE GOES HERE' not in texts
        title = next(s for s in shapes if s.name == 'ITEM01_TITLEBODY')
        assert title.text_frame.paragraphs[0].runs[0].font.name == 'Cambria'
        assert len({s.shape_id for s in shapes}) == len(shapes)


@pytest.mark.skipif(not tool_path('ffmpeg') or not tool_path('ffprobe'), reason='Requires FFmpeg')
def test_join_and_embed_bilingual_ranges(tmp_path):
    p = make_project(tmp_path)
    bundle = tmp_path / 'chunks'; bundle.mkdir()
    scripts = [{'slideId': s['id'], 'text': 'الف '*750} for s in p.slides()[:2]]
    voice.import_scripts(p, 'fa', {'slides': scripts})
    manifest = voice.export_exchange(p, 'fa', bundle)
    assert len(manifest['chunks']) == 2
    for part in manifest['chunks']:
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','anullsrc=r=44100:cl=mono',
                        '-t','1','-codec:a','libmp3lame',str(bundle / part['filename'])], check=True)
    voice.join_parts(p, 'persian', bundle/'manifest.json', bundle)
    first = bundle / 'part_001.mp3'
    voice.import_recording(p, 'english', 'en', first)
    voice.assign(p, 'curated_1', 'fa', 'persian', 100, 750)
    voice.assign(p, 'curated_2', 'fa', 'persian', 850, 1780)
    voice.assign(p, 'curated_1', 'en', 'english')
    assert len(voice.assignments(Project(p.root))) == 3
    with pytest.raises(ValueError, match='language'):
        voice.assign(p, 'curated_1', 'en', 'persian')
    audio_out = tmp_path/'voice.pptx'
    # Private curated files may be absent in CI. Best effort retains slide order
    # and still embeds valid clips even when that visual resource is unavailable.
    summary = build_project(p, audio_out, lang='fa')
    assert summary['output'] == str(audio_out)
    with ZipFile(audio_out) as z:
        assert len([n for n in z.namelist() if n.startswith('ppt/media/') and n.endswith('.mp3')]) == 2
    ppt = Presentation(audio_out)
    for slide in (ppt.slides[2], ppt.slides[3]):
        assert slide._element.xpath('.//p:audio//p:cond')[0].get('delay') == '0'
        assert 'الف' in slide.notes_slide.notes_text_frame.text
