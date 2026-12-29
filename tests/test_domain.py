from ppb.application.validate import validate
from ppb.domain.model import Presentation, Section, Slide, norm, short_heading


def test_normalize_and_adjacent_index_groups():
    section = Section('sec', 'Section', None, [Slide('one',' Ａ ','First topic'), Slide('two','a','Second issue')])
    assert norm(' Ａ ') == norm('a')
    assert short_heading('First topic') == 'FT'
    assert section.index() == [{'title':' Ａ ','slideIds':['one','two']}]
    section.slides.extend([Slide('three','B','Third axis'), Slide('four','a','Final choice')])
    doc = Presentation('pres','Deck',None,[section])
    assert ('sections[0].slides[3].title','nonadjacent_title') in validate(doc)[0]


def test_short_heading_collisions_and_unknown_references():
    one = Slide('one','A','First topic',reference_ids=['missing'])
    two = Slide('two','B','Future trends')
    doc = Presentation('pres','Deck',None,[Section('sec','Section',None,[one,two])])
    assert {code for _, code in validate(doc)[0]} == {'duplicate_short_heading','unknown_reference:missing'}
