import json
from pathlib import Path

from PIL import Image
from pydantic import ValidationError
from pptx import Presentation
import pytest

from ppb.application.edit import apply_answers
from ppb.application.prepare import prepare
from ppb.application.validate import validate
from ppb.domain.visuals import VISUAL
from ppb.rendering.pptx_renderer import build
from ppb.serialization.readers import read

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'


@pytest.mark.parametrize('update', [
    {'steps': ['x'] * 7}, {'steps': ['x' * 25, 'Valid']},
    {'steps': [' ', 'Valid']}, {'steps': ['A', 'B'], 'geometry': [0, 0]},
])
def test_process_rejects_unsupported_inputs(update):
    with pytest.raises(ValidationError):
        VISUAL.validate_python({'id':'vis','type':'process','title':'Plan', **update})


@pytest.mark.parametrize('values', [[1, float('nan')], [1, 2, 3], ['1', 2], [1, 2e12]])
def test_chart_rejects_bad_series(values):
    with pytest.raises(ValidationError):
        VISUAL.validate_python(dict(id='vis',type='chart',title='Rate',categories=['A','B'],values=values,unit='hours',kind='bar'))


def test_photo_rejects_traversal_or_url():
    for bad in ('../item.jpg','assets/item.jpg','https://example.org/item.jpg','item.svg'):
        with pytest.raises(ValidationError):
            VISUAL.validate_python(dict(id='vis',type='photo',title='Photo',filename=bad,alt='Sample'))


def test_enrichment_flow(tmp_path):
    canonical, _, _ = prepare(EX / 'basic.xml', tmp_path / 'initial')
    ready = apply_answers(canonical, EX / 'basic.answers.json', tmp_path / 'ready.json')
    canonical, prompt, form = prepare(ready, tmp_path / 'enrich', visuals=True)
    request = json.loads(form.read_text(encoding='utf8'))
    assert [row['field'] for row in request['requests']] == ['visual', 'visual']
    assert request['capabilities']['process']['fields']['steps']['maxItems'] == 6
    assert 'leave its value null' in prompt.read_text(encoding='utf8')
    resolved = apply_answers(canonical, EX / 'visual.answers.json', tmp_path / 'resolved.json')
    doc = read(resolved)
    assert doc.sections[0].slides[0].content[0].text.startswith('Record')
    assert not validate(doc, strict=True)[0]
    template = ROOT / 'templates' / 'Template.pptx'
    if not template.is_file():
        pytest.skip('Owner-supplied template is not included')
    deck = Presentation(build(doc, template, tmp_path / 'out.pptx'))
    assert len(deck.slides) == 5
    assert any('Hours (demo data)' in s._element.xml for s in deck.slides[2].shapes)
    assert any(s.has_text_frame and 'Measure the result' in s.text for s in deck.slides[3].shapes)


def test_local_photo_decodes_and_preserves_aspect_ratio(tmp_path):
    from ppb.rendering.visuals import _photo

    block = VISUAL.validate_python(dict(id='vis',type='photo',filename='item.png',title='A',alt='Blue test pixel grid'))
    with pytest.raises(ValueError, match='missing asset'):
        _photo(block, tmp_path)
    source = tmp_path / 'item.png'
    source.write_bytes(b'Not an image')
    with pytest.raises(ValueError, match='invalid'):
        _photo(block, tmp_path)
    Image.new('RGB', (2000, 1000), 'blue').save(source)
    stream, size = _photo(block, tmp_path)
    with Image.open(stream) as decoded:
        assert size == decoded.size == (1800, 900)
