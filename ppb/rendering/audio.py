"""Experimental native OOXML audio adapter; slideshow playback needs desktop QA."""
from io import BytesIO

from PIL import Image
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Pt


def embed_mp3(slide, path):
    # Placeholder movie art is unsuitable for hidden narration. A transparent
    # poster also protects static/alternate viewers that display the media shape.
    poster = BytesIO()
    Image.new('RGBA',(2,2),(0,0,0,0)).save(poster,format='PNG')
    poster.seek(0)
    shape = slide.shapes.add_movie(str(path), Pt(2), Pt(2), Pt(1), Pt(1), poster, mime_type='audio/mpeg')
    xml = shape._element
    xml.xpath('./p:nvPicPr/p:cNvPr')[0].set('hidden', '1')
    media = xml.xpath('.//a:videoFile')[0]
    original = media.get(qn('r:link'))
    target = slide.part.related_part(original)
    media.tag = qn('a:audioFile')
    media.set(qn('r:link'), slide.part.relate_to(target, RT.AUDIO))
    slide.part.drop_rel(original)
    for node in slide._element.xpath('.//p:video'):
        if node.xpath('.//p:spTgt')[0].get('spid') == str(shape.shape_id):
            node.tag = qn('p:audio')
            node.xpath('.//p:cond')[0].set('delay', '0')
            node.xpath('./p:cMediaNode')[0].set('showWhenStopped', '0')
            return
    raise RuntimeError('Audio timing node missing')
