"""Independent producer/consumer checks, plus real PPTX package integration."""
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
import pytest

from ppb.advanced.runtime import tool_path
from ppb.advanced.runtime import tool
from ppb.authoring import content_mix, strategy
from ppb.authoring.pipeline import Pipeline
from ppb.authoring.research import Research
from ppb.rendering.native_show import remove_panels_for_static_export, Show

TEMPLATE = 'templates/Template.pptx'
IN = {'topic':'Capped pilot','audience':'Risk leads','decision':'Run a controlled pilot',
      'barrier':'risk','success':'Sign a decision with a loss cap', 'availableRoles':['Slide','SlideCompare']}


def test_strategy_separate_from_research():
    brief = strategy.propose(IN)
    assert brief['state']=='proposed' and brief['route']=='Risk resolution'
    assert [s['slideRole'] for s in brief['sections']]==['Slide','SlideCompare','Slide']
    assert strategy.template_choice(brief,[TEMPLATE])['selected']==TEMPLATE


def test_real_composition_detects_chart_and_grouped_phrase(tmp_path):
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = 'Demand trend'
    group = slide.shapes.add_group_shape()
    text = group.shapes.add_textbox(Inches(1), Inches(2), Inches(2), Inches(.6))
    text.text = 'Scope is illustrative'
    chart = ChartData()
    chart.categories = ['A', 'B']
    chart.add_series('sample', (2, 3))
    slide.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(4), Inches(2), Inches(4), Inches(3), chart)
    path = tmp_path/'custom.pptx'; presentation.save(path)
    xml = tmp_path/'mix.xml'; content_mix.write_xml(path,xml)
    sample = etree.parse(xml).xpath('//composition[@origin="slide"]')[0]
    assert sample.xpath('slot[@kind="chart"]/@chartType')==['LINE']
    assert '/' in sample.xpath('slot[@kind="phrase"]/@id')[0]
    units = [{'kind':'title','text':'Pilot trend'}, {'kind':'phrase','text':'Scope is hypothetical'},
             {'kind':'chart','chartType':'LINE'}]
    assert content_mix.match(content_mix.inspect(path),units)['choices'][0]['origin']=='slide'
    units[1]['text'] += ' and nowhere enough space'
    assert content_mix.match(content_mix.inspect(path),units)['status']=='template-redesign'
    assert 'Propose a fit' in content_mix.fit_prompt(path,units)


def test_research_ingest_citation_and_atomic_rejection(tmp_path):
    source = tmp_path/'source.txt'; source.write_text('The control group settled in six minutes.',encoding='utf-8')
    repo = Research(tmp_path/'research.sqlite3')
    repo.collect(source,'https://example.com/record')
    hit = repo.find('control')[0]
    note = dict(question='What was measured?', text='The comparison used a control group.',kind='observation',
                passageIds=[hit['passageId']])
    repo.add_note(note)
    assert repo.notes()['notes'][0]['citations'][0]['uri']=='https://example.com/record'
    with pytest.raises(ValueError,match='Unknown passage'):
        repo.add_note(note | {'passageIds':[999]})
    assert len(repo.notes()['notes']) == 1


def test_fifo_validates_external_reply_and_resumes_after_reopen(tmp_path):
    db = tmp_path/'queue.sqlite3'; q = Pipeline(db)
    result = q.enqueue([{'port':'strategy.v1','args':IN,'mode':'ai'},
                        {'port':'template.v1','args':{'candidates':[TEMPLATE]}}])
    key = result['jobId']
    other = q.enqueue([{'port':'strategy.v1','args':IN}])['jobId']
    waiting = q.tick()
    assert waiting['status']=='waiting_ai' and q.tick()['jobId']==key
    response = waiting['ticket']['responseEnvelope']
    with pytest.raises(ValueError, match='different request'):
        q.submit(key,response | {'requestId':'foreign'})
    with pytest.raises(ValueError, match='success criterion'):
        q.submit(key,response | {'result':response['result'] | {'success':'Changed'}})
    assert Pipeline(db).submit(key,response)['status']=='waiting_review'
    assert q.status(other)['status']=='queued'
    assert Pipeline(db).review(key,True)['status']=='queued'
    assert Pipeline(db).tick()['results']['template.v1']['selected']==TEMPLATE
    assert q.tick()['id']==other


def test_pipeline_links_and_parallel_ports(tmp_path):
    book = tmp_path/'e.txt'; book.write_text('A baseline belongs in the report.',encoding='utf-8')
    research = str(tmp_path/'research.sqlite3'); Research(research).collect(book)
    q = Pipeline(tmp_path/'queue.sqlite3')
    with pytest.raises(ValueError,match='earlier stage'):
        q.enqueue([{'port':'template.v1','args':{'candidates':[TEMPLATE]}}])
    key = q.enqueue([{'port':'strategy.v1','args':IN},[
        {'port':'template.v1','args':{'candidates':[TEMPLATE]}},
        {'port':'research.find.v1','args':{'db':research,'query':'baseline'}}]])['jobId']
    assert q.tick()['status']=='waiting_review'
    q.review(key,True)
    result = q.tick(); assert result['status']=='done'
    assert result['results']['research.find.v1']['passages'][0]['locator']=='line 1'


def test_native_show_rejects_mixed_clocks():
    with pytest.raises(ValueError,match='does not take timestamps'):
        Show.model_validate({'schemaVersion':2,'mode':'next','plugin':'terminal','title':'Demo',
                             'frames':[{'atMs':120,'lines':['echo']}]})


def test_native_timing_structure_and_static_original(tmp_path):
    if not all(tool_path(x) for x in ('ffmpeg','ffprobe')):
        pytest.skip('requires FFmpeg and FFprobe')
    from examples.native_show.create_input import fixture
    from ppb.application.build import export
    from ppb.serialization.readers import from_dict
    data, key = fixture()
    track = tmp_path/'voice.mp3'
    tool('ffmpeg','-v','error','-f','lavfi','-i','sine=d=3','-codec:a','libmp3lame','-threads','2',track)
    out = tmp_path/'native.pptx'
    report = export(from_dict(data), TEMPLATE, out, tracks={key:track})
    assert report['status']=='completed'
    with ZipFile(out) as package:
        slide = lambda n: etree.fromstring(package.read(f'ppt/slides/slide{n}.xml'))
        px = {'p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
        manual, timed = slide(3),slide(4)
        nodes = lambda tree,x: tree.xpath(x,namespaces=px)
        assert nodes(manual,'.//p:nextCondLst/p:cond/@evt')==['onNext']
        assert len(nodes(manual,'.//p:cTn[@nodeType="mainSeq"]/p:childTnLst/p:par'))==3
        assert len(nodes(manual,'.//p:cTn[@nodeType="clickEffect"]'))==3
        assert nodes(timed,'.//p:audio//p:cond/@delay')==['0']
        assert set(nodes(timed,'.//p:cTn[@nodeType="withEffect"]/p:stCondLst/p:cond/@delay'))=={'600','1300','2100'}
        assert not nodes(timed,'.//p:video') and not nodes(manual,'.//p:video')
        for tree in (manual,timed):
            ids = nodes(tree,'.//p:cTn/@id'); assert len(set(ids))==len(ids)
            assert set(nodes(tree,'.//p:spTgt/@spid')) <= set(nodes(tree,'.//p:cNvPr/@id'))
    deck = Presentation(out)
    assert remove_panels_for_static_export(deck)
    assert any(s.has_text_frame and 'Original content' in s.text for s in deck.slides[2].shapes)


def test_bad_native_slide_does_not_stop_other_slides(tmp_path):
    from examples.native_show.create_input import fixture
    from ppb.application.build import export
    from ppb.serialization.readers import from_dict
    data, _ = fixture()  # The timed slide intentionally gets no MP3.
    result = export(from_dict(data),TEMPLATE,tmp_path/'degraded.pptx',best_effort=True)
    assert result['status']=='completed_with_errors'
    assert [x['slideNumber'] for x in result['issues'] if x['stage']=='native-show']==[4]
    assert len(Presentation(result['output']).slides)==5
