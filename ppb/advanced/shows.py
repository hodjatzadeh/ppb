"""Version 1 timed plugins: validated data in, deterministic RGB frames out.

Slide authors choose content and millisecond cues, not PowerPoint coordinates.
Plugins are trusted Python installed by the operator, never loaded from a deck.
"""
from dataclasses import dataclass
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path
from typing import Callable, Literal
import textwrap

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)


class Cue(Model):
    atMs: int = Field(ge=0, le=120000)
    text: str = Field(min_length=1, max_length=110)


class TextShow(Model):
    title: str = Field(min_length=1, max_length=42)
    cues: list[Cue] = Field(min_length=1, max_length=12)


class Photo(Model):
    asset: str = Field(min_length=1, max_length=200)
    caption: str = Field(min_length=1, max_length=125)


class Album(Model):
    photos: list[Photo] = Field(min_length=1, max_length=8)


class Globe(Model):
    earth: str = Field(min_length=1, max_length=200)
    region: str = Field(min_length=1, max_length=200)
    label: str = Field(min_length=1, max_length=44)
    focusX: float = Field(default=0.55, ge=0.10, le=0.90)
    focusY: float = Field(default=0.33, ge=0.10, le=0.90)


class Zoom(Model):
    labels: list[str] = Field(min_length=2, max_length=6)
    values: list[float] | None = Field(default=None, min_length=2, max_length=6)
    units: str = Field(default='', max_length=24)
    focus: int = Field(ge=0)
    explanation: str = Field(min_length=1, max_length=120)

    @model_validator(mode='after')
    def check_points(self):
        if any(not item.strip() or len(item) > 18 for item in self.labels) or self.focus >= len(self.labels):
            raise ValueError('Use labels of 1–18 characters and an existing zero-based focus index')
        if self.values is not None and (not self.units or len(self.values) != len(self.labels) or
                                        not max(self.values) > 0 or min(self.values) < 0):
            raise ValueError('Bar charts need nonnegative values, at least one positive value and units')
        return self


class Event(Model):
    plugin: str = Field(min_length=1, max_length=40)
    startMs: int = Field(ge=0, le=120000)
    endMs: int = Field(ge=1, le=120000)
    transition: Literal['cut', 'fade', 'wipe'] = 'fade'
    transitionMs: int = Field(default=240, ge=0, le=2000)
    data: dict


class Timeline(Model):
    schemaVersion: Literal[1]
    events: list[Event] = Field(min_length=1, max_length=24)


@dataclass(frozen=True)
class Plugin:
    schema: type[BaseModel]
    prepare: Callable
    description: str


@dataclass(frozen=True)
class Theme:
    background: str = '#132630'
    ink: str = '#F1F7F7'
    accent: str = '#79DFC1'
    font: str = 'DejaVuSans.ttf'


@dataclass(frozen=True)
class Context:
    size: tuple[int, int]
    assets: Path
    theme: Theme

    def image(self, name):
        target = (self.assets / name).resolve()
        if not target.is_relative_to(self.assets.resolve()) or target.suffix.lower() not in ('.jpg', '.jpeg', '.png', '.webp'):
            raise ValueError('Use a local JPEG/PNG/WebP under the asset folder')
        if not target.is_file() or target.stat().st_size > 15 * 1024 * 1024:
            raise ValueError(f'Missing or oversized asset: {name}')
        with Image.open(target) as data:
            if data.width * data.height > 16_000_000:
                raise ValueError('Image exceeds 16 megapixels')
            data = ImageOps.exif_transpose(data).convert('RGB')
            data.thumbnail((1800, 1800))
            return data


@lru_cache(maxsize=64)
def _font(font, size):
    for name in (font, 'DejaVuSans.ttf', 'arial.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def canvas(ctx):
    """Draw in fixed logical units; downsample to the actual slot at the boundary."""
    return Image.new('RGB', (900, 426), ctx.theme.background)


def label(draw, ctx, xy, text, size=26, color=None, *, anchor=None, font=None):
    draw.multiline_text(xy, text, font=_font(font or ctx.theme.font, size),
                        fill=color or ctx.theme.ink, spacing=8, anchor=anchor)


def _phase(t):
    t = max(0., min(1., t))
    return t * t * (3. - 2. * t)


def _visible(data, ms):
    return [cue.text for cue in data.cues if cue.atMs <= ms]


def _text_variant(kind):
    def prepare(data, ctx):
        def render(ms, progress):
            image = canvas(ctx)
            d = ImageDraw.Draw(image)
            visible = _visible(data, ms)
            accent = ctx.theme.accent
            if kind == 'terminal':
                d.rounded_rectangle((24, 22, 876, 404), 15, fill='#08171F', outline='#3B535D', width=2)
                for i, c in enumerate(('#DF907E', '#E5C58B', accent)):
                    d.ellipse((45+22*i, 42, 55+22*i, 52), fill=c)
                label(d, ctx, (134, 34), data.title, 19)
                d.line((40, 70, 860, 70), fill='#3B535D', width=2)
                for i, line in enumerate(visible[-5:]):
                    label(d, ctx, (54, 94+53*i), '> '+textwrap.shorten(line, 54), 25,
                          accent if i == len(visible[-5:])-1 else None, font='DejaVuSansMono.ttf')
            elif kind == 'blackboard':
                d.rounded_rectangle((22, 20, 878, 402), 14, fill='#203D38', outline='#91A7A0', width=3)
                label(d, ctx, (49, 43), data.title, 32, accent)
                for i, line in enumerate(visible[-4:]):
                    label(d, ctx, (52, 110+66*i), '— '+textwrap.shorten(line, 54), 27)
                    d.line((52, 150+66*i, 841, 150+66*i), fill='#435B55', width=2)
            elif kind == 'tv':
                d.rounded_rectangle((50, 20, 850, 394), 28, fill='#25414A', outline='#57717A', width=4)
                d.rounded_rectangle((75, 48, 745, 364), 20, fill='#101D28')
                d.ellipse((775, 80, 793, 98), fill=accent)
                label(d, ctx, (106, 73), data.title, 25, accent)
                if visible:
                    label(d, ctx, (106, 139), textwrap.fill(visible[-1], 26), 34)
                for y in range(278, 338, 12):
                    d.line((777, y, 827, y), fill='#92A5AC', width=2)
            else:  # Rotating record + timed lyrics/captions; deliberately no soundtrack.
                cx, cy, r = 226, 226, 146
                d.ellipse((cx-r, cy-r, cx+r, cy+r), fill='#091822', outline='#587079', width=4)
                for radius in (58, 81, 104, 126):
                    d.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline='#3C535F', width=2)
                d.ellipse((cx-44, cy-44, cx+44, cy+44), fill=accent)
                a = ms / 1200 * 2*pi
                d.line((cx, cy, cx+133*cos(a), cy+133*sin(a)), fill='#CFDADB', width=4)
                label(d, ctx, (430, 75), data.title, 28, accent)
                if visible:
                    label(d, ctx, (430, 150), textwrap.fill(visible[-1], 22), 31)
            return image
        return render
    return prepare


def _album(data, ctx):
    pictures = [(ImageOps.fit(ctx.image(x.asset), (900, 426)), x.caption) for x in data.photos]
    def render(ms, progress):
        position = min(progress * len(pictures), len(pictures) - 0.000001)
        i = int(position)
        image, caption = pictures[i]
        if i and position-i < 0.22:
            image = Image.blend(pictures[i-1][0], image, _phase((position-i)/0.22))
        overlay = Image.new('RGBA', image.size)
        d = ImageDraw.Draw(overlay)
        d.rounded_rectangle((552, 30, 876, 395), 16, fill=(9, 25, 35, 176))
        label(d, ctx, (580, 56), 'FIELD NOTES', 21, ctx.theme.accent)
        label(d, ctx, (580, 115), textwrap.fill(caption, 17), 27)
        return Image.alpha_composite(image.convert('RGBA'), overlay).convert('RGB')
    return render


def _globe(data, ctx):
    overview = ctx.image(data.earth)
    region = ImageOps.fit(ctx.image(data.region), (900, 426))
    def render(ms, progress):
        p = _phase(progress / 0.72)
        edge = 380 + round(650*p)
        earth = ImageOps.fit(overview, (edge, edge))
        scene = Image.new('RGB', (900, 426), '#030605')
        scene.paste(earth, (round(450-edge*(0.5+p*(data.focusX-0.5))), round(213-edge*(0.5+p*(data.focusY-0.5)))))
        scene = Image.blend(scene, region, _phase((progress-0.52)/0.22))
        draw = ImageDraw.Draw(scene)
        draw.rounded_rectangle((25, 338, 585, 402), 10, fill='#102730')
        label(draw, ctx, (45, 352), data.label, 27, ctx.theme.ink)
        return scene
    return render


def _zoom(data, ctx):
    def render(ms, progress):
        image = canvas(ctx)
        d = ImageDraw.Draw(image)
        p = _phase(progress/0.48)
        width = round(820 - 365*p)
        color = ctx.theme.accent
        if data.values is not None:
            maximum = max(data.values)
            label(d, ctx, (32, 22), data.units, 23)
            bar_height = min(35, 280 // len(data.labels))
            for i, (name, value) in enumerate(zip(data.labels, data.values)):
                y = 75+i*(305//len(data.labels))
                label(d, ctx, (32, y), textwrap.shorten(name, 18), 18)
                end = 218+round((width-242)*value/maximum)
                d.rectangle((218, y, end, y+bar_height), fill=color if i == data.focus else '#67828A')
                label(d, ctx, (end+8, y+1), f'{value:g}', 19)
        else:
            cell = (width-45) // len(data.labels)
            for i, name in enumerate(data.labels):
                x = 30+i*cell
                fill = color if i == data.focus else '#48646D'
                d.rounded_rectangle((x, 160, x+cell-7, 241), 7, fill=fill)
                label(d, ctx, (x+7, 173), '\n'.join(textwrap.wrap(name, max(4, cell//11))), 17,
                      ctx.theme.background if i == data.focus else ctx.theme.ink)
        if progress > 0.44:
            d.rounded_rectangle((511, 62, 876, 364), 14, fill='#294650')
            label(d, ctx, (539, 92), data.labels[data.focus], 26, color)
            label(d, ctx, (539, 151), textwrap.fill(data.explanation, 20), 24)
        return image
    return render


REGISTRY = {
    'terminal': Plugin(TextShow, _text_variant('terminal'), 'Display-only terminal; no execution'),
    'tv': Plugin(TextShow, _text_variant('tv'), 'Timed captions on a graphical television'),
    'turntable': Plugin(TextShow, _text_variant('turntable'), 'Rotating record and timed supplied text; no music generation'),
    'blackboard': Plugin(TextShow, _text_variant('blackboard'), 'Progressively revealed board notes'),
    'globe': Plugin(Globe, _globe, 'Zoom on Earth and dissolve to a supplied regional image'),
    'album': Plugin(Album, _album, 'Supplied photographs with translucent caption panel'),
    'chart-zoom': Plugin(Zoom, _zoom, 'Focus on a chart bar or diagram node and show an explanation'),
}


def capabilities(registry=None):
    return {name: {'description': p.description, 'dataSchema': p.schema.model_json_schema()}
            for name, p in (REGISTRY if registry is None else registry).items()}


def compile_timeline(raw, context, duration_ms, registry=None):
    """Return compositing plan. No active cue => the original body is returned."""
    registry = REGISTRY if registry is None else registry
    timeline = Timeline.model_validate(raw)
    result = []
    previous = 0
    for e in timeline.events:
        length = e.endMs-e.startMs
        blend = 0 if e.transition == 'cut' else e.transitionMs
        if e.startMs < previous or length <= 0 or e.endMs >= duration_ms or blend * 2 > length:
            raise ValueError('Shows must be ordered, nonoverlapping, finish before slide end, and fit both transitions')
        if e.plugin not in registry:
            raise ValueError(f'Unsupported temporary show: {e.plugin}')
        plugin = registry[e.plugin]
        data = plugin.schema.model_validate(e.data)
        if isinstance(data, TextShow):
            cues = [cue.atMs for cue in data.cues]
            if cues != sorted(set(cues)) or cues[-1] >= length:
                raise ValueError('Text cues must be unique, increasing and inside the show')
        result.append((e, length, blend, plugin.prepare(data, context)))
        previous = e.endMs

    def frame(ms, base):
        for event, length, blend, paint in result:
            if event.startMs <= ms < event.endMs:
                local = ms-event.startMs
                overlay = paint(local, local/length).resize(context.size, Image.Resampling.BILINEAR)
                alpha = _phase(min(local, length-local)/blend) if blend else 1.0
                if event.transition == 'wipe':
                    edge = int(context.size[0]*alpha)
                    result_frame = base.copy()
                    result_frame.paste(overlay.crop((0, 0, edge, context.size[1])), (0, 0))
                    return result_frame
                return Image.blend(base, overlay, alpha)
        return base
    return frame
