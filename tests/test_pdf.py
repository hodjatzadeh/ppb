from decimal import Decimal
import os
from pathlib import Path

from pptx import Presentation
from pypdf import PdfReader, PdfWriter
import pytest

from ppb.rendering.pdf import export_pdf


def fixture_deck(path, width=11652250, height=7308854):
    deck = Presentation()
    deck.slide_width, deck.slide_height = width, height
    for _ in range(2):
        deck.slides.add_slide(deck.slide_layouts[6])
    deck.save(path)
    return tuple(Decimal(value) / 12700 for value in (width,height))


def stub(count, width, height):
    def converter(_source, working):
        writer = PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width=width, height=height)
        file = working / 'test.pdf'
        writer.write(file)
        return file
    return converter


def test_pdf_exact_media_and_crop_on_custom_size(tmp_path):
    source, target = tmp_path / 'source.pptx', tmp_path / 'export.pdf'
    width, height = fixture_deck(source)
    export_pdf(source, target, converter=stub(2, float(width)+.009, float(height)-.015))
    for page in PdfReader(target).pages:
        for box in (page.mediabox, page.cropbox):
            assert float(box.width) == pytest.approx(float(width), abs=.0001, rel=0)
            assert float(box.height) == pytest.approx(float(height), abs=.0001, rel=0)


@pytest.mark.parametrize('count,width,height,match', [(2,612,792,'slide-sized'),(1,960,540,'page count')])
def test_pdf_rejects_paper_or_missing_pages_without_replacing_output(tmp_path,count,width,height,match):
    source, target = tmp_path / 'source.pptx', tmp_path / 'export.pdf'
    fixture_deck(source, 12192000, 6858000)
    target.write_bytes(b'keep this')
    with pytest.raises(ValueError, match=match):
        export_pdf(source, target, converter=stub(count,width,height))
    assert target.read_bytes() == b'keep this'


@pytest.mark.skipif(not (os.environ.get('PPB_OFFICE_HELPER') or os.environ.get('PPB_TEST_LIBREOFFICE') == '1'),
                    reason='Set PPB_TEST_LIBREOFFICE=1 and configure a working LibreOffice converter')
def test_real_libreoffice_on_custom_size(tmp_path):
    source, target = tmp_path / 'source.pptx', tmp_path / 'export.pdf'
    width, height = fixture_deck(source)
    export_pdf(source, target)
    assert len(reader := PdfReader(target).pages) == 2
    assert float(reader[0].mediabox.width) == pytest.approx(float(width), abs=.0001, rel=0)
    assert float(reader[1].mediabox.height) == pytest.approx(float(height), abs=.0001, rel=0)
