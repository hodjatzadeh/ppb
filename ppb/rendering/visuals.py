"""Template body-slot renderers for typed visual blocks."""
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Pt

from ppb.domain.visuals import Chart, Photo, Process


def _chart(block):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(6.4, 4.1), dpi=160, layout='constrained')
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.spines[['top', 'right']].set_visible(False)
    if block.kind == 'bar':
        ax.barh(block.categories, block.values, color='#245486')
        ax.invert_yaxis()
        ax.set_xlabel(block.unit)
        ax.grid(axis='x', alpha=.22)
    else:
        ax.plot(block.categories, block.values, color='#245486', marker='o', linewidth=2.5)
        ax.tick_params(axis='x', labelrotation=30)
        for tick in ax.get_xticklabels():
            tick.set_ha('right')
        ax.set_ylabel(block.unit)
        ax.grid(axis='y', alpha=.22)
    ax.set_axisbelow(True)
    stream = BytesIO()
    canvas.print_png(stream)
    stream.seek(0)
    return stream, (1024, 656)


def _photo(block, assets):
    if assets is None:
        raise ValueError(f'{block.id}: supply an assets directory for {block.filename}')
    root = Path(assets).resolve()
    path = (root / block.filename).resolve()
    if path.parent != root or not path.is_file():
        raise ValueError(f'{block.id}: missing asset or asset is outside the selected folder: {block.filename}')
    if path.stat().st_size > 15 * 1024 * 1024:
        raise ValueError(f'{block.filename}: photo exceeds 15 MiB')
    try:
        with Image.open(path, formats=['JPEG', 'PNG']) as src:
            if src.width * src.height > 16_000_000:
                raise ValueError(f'{block.filename}: photo exceeds 16 megapixels')
            image = ImageOps.exif_transpose(src).convert('RGB')
            image.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
            stream = BytesIO()
            image.save(stream, format='PNG')
            stream.seek(0)
            return stream, image.size
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError(f'{block.filename}: invalid PNG/JPEG photo') from exc


def draw_visual(slide, block, body, assets, has_text):
    x, y, w, h = body.left, body.top, body.width, body.height
    if has_text:
        gap = Pt(18)
        body.width = int(w * .40)
        x += body.width + gap
        w -= body.width + gap
    else:
        body.text = ''
    if w < Pt(265) or h < Pt(245):
        raise ValueError(f'{block.id}: selected template does not have enough body space for the visual')
    title = slide.shapes.add_textbox(x, y, w, Pt(50))
    title.text_frame.word_wrap = True
    title.text_frame.paragraphs[0].text = block.title
    title.text_frame.paragraphs[0].font.size = Pt(17)
    title.text_frame.paragraphs[0].font.bold = True
    title.text_frame.paragraphs[0].font.color.rgb = RGBColor.from_string('183B60')
    y += Pt(50)
    h -= Pt(50)
    if isinstance(block, Process):
        gap = Pt(5)
        height = min(Pt(54), (h - gap * (len(block.steps)-1)) // len(block.steps))
        for i, step in enumerate(block.steps, 1):
            shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, height)
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string('E4EFF7')
            shape.line.fill.background()
            shape.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            shape.text_frame.word_wrap = False
            p = shape.text_frame.paragraphs[0]
            p.text = f'{i:02}   {step}'
            p.font.size = Pt(12)
            p.font.color.rgb = RGBColor.from_string('183B60')
            y += height + gap
        return
    stream, (iw, ih) = _chart(block) if isinstance(block, Chart) else _photo(block, assets)
    ratio = min(w / iw, h / ih)
    dw, dh = int(iw * ratio), int(ih * ratio)
    picture = slide.shapes.add_picture(stream, x+(w-dw)//2, y, dw, dh)
    alt = block.alt if isinstance(block, Photo) else f'{block.title} ({block.unit}): ' + '; '.join(f'{k}: {v:g}' for k, v in zip(block.categories, block.values))
    picture._element.nvPicPr.cNvPr.set('descr', alt)
