from pathlib import Path
import json
import subprocess
from zipfile import ZipFile

import pytest
from pptx import Presentation

from ppb.advanced.runtime import tool_path
from ppb.application.edit import apply_answers
from ppb.application.prepare import prepare
from ppb.application.validate import validate
from ppb.application.voice import mp3_tracks
from ppb.rendering.pptx_renderer import build
from ppb.serialization.readers import read

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'
TEMPLATE = ROOT / 'templates/Template.pptx'


def ready(tmp):
    canonical, prompt, data = prepare(EX / 'basic.xml', tmp)
    requests = json.loads(data.read_text())['requests']
    assert len(requests) == 3
    assert 'sld_001_001' in prompt.read_text()
    assert validate(read(canonical), strict=True)[0]
    result = apply_answers(canonical, EX / 'basic.answers.json', tmp / 'resolved.json')
    doc = read(result)
    assert not validate(doc, strict=True)[0]
    return doc


def test_basic_to_pptx(tmp_path):
    doc = ready(tmp_path)
    template_bytes = TEMPLATE.read_bytes()
    pptx = build(doc, TEMPLATE, tmp_path / 'test.pptx')
    deck = Presentation(pptx)
    assert len(deck.slides) == 5
    assert 'Set the baseline' in ' '.join(s.text for s in deck.slides[2].shapes if s.has_text_frame)
    assert b'hlinksldjump' in deck.slides[1]._element.xml.encode()
    assert TEMPLATE.read_bytes() == template_bytes


def test_canonical_examples():
    left, right = (read(EX / ('ppb_presentation_example_v0.1.' + ext)) for ext in ['json','xml'])
    assert left.to_dict() == right.to_dict()
    assert any(code == 'min_items_2' for _, code in validate(right, strict=True)[0])


def test_section_only(tmp_path):
    src = tmp_path / 'section.xml'
    src.write_text('<Section Title="Unit"><Slide Title="Item">Text</Slide></Section>')
    assert read(src).sections[0].slides[0].content[0].text == 'Text'


def test_audio_package(tmp_path):
    ffmpeg = tool_path('ffmpeg')
    if not ffmpeg: pytest.skip('FFmpeg is unavailable')
    doc = ready(tmp_path)
    with pytest.raises(ValueError, match='Missing narration'):
        mp3_tracks(doc, tmp_path, require_all=True)
    mp3 = tmp_path / 'sld_001_001.mp3'
    subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i','anullsrc=r=22050:cl=mono','-t','0.3','-threads','2',str(mp3)], check=True)
    tracks, missing = mp3_tracks(doc, tmp_path)
    assert missing == ['sld_001_002']
    pptx = build(doc, TEMPLATE, tmp_path / 'test_audio.pptx', tracks=tracks)
    with ZipFile(pptx) as z:
        media = [n for n in z.namelist() if n.endswith('.mp3')]
        assert len(media) == 1 and z.read(media[0]) == mp3.read_bytes()
        xml = z.read('ppt/slides/slide3.xml')
        assert b'<p:audio>' in xml and b'delay="0"' in xml
        assert b'/audio"' in z.read('ppt/slides/_rels/slide3.xml.rels')
