"""Typed semantic visuals; no renderer geometry or file I/O here."""
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints, TypeAdapter, model_validator

ShortLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]


class Visual(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: str = Field(min_length=1)
    title: Title


class Chart(Visual):
    type: Literal['chart']
    categories: list[ShortLabel] = Field(min_length=2, max_length=6)
    values: list[FiniteFloat] = Field(min_length=2, max_length=6)
    unit: ShortLabel
    kind: Literal['bar', 'line']

    @model_validator(mode='after')
    def check_series(self):
        if len(self.categories) != len(self.values):
            raise ValueError('Categories and values must have equal lengths')
        if len(set(self.categories)) != len(self.categories):
            raise ValueError('Categories must be unique')
        if any(abs(value) > 1e12 for value in self.values):
            raise ValueError('Absolute values cannot exceed 10^12; rescale the unit')
        return self


class Photo(Visual):
    type: Literal['photo']
    filename: str = Field(max_length=100)
    alt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]

    @model_validator(mode='after')
    def check_filename(self):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.(png|jpe?g)', self.filename, re.I):
            raise ValueError('Use a PNG/JPEG filename only, not a path or URL')
        return self


class Process(Visual):
    type: Literal['process']
    steps: list[ShortLabel] = Field(min_length=2, max_length=6)


class CuratedItem(BaseModel):
    """Short source-backed copy that fits the reviewed named slots."""
    model_config = ConfigDict(extra='forbid', strict=True)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=70)]
    year: Annotated[str, StringConstraints(pattern=r'^\d{4}$')] | None = None

    @model_validator(mode='after')
    def single_line(self):
        if any(len(text.splitlines()) != 1 for text in (self.title, self.body)):
            raise ValueError('Curated item title and body must each be one line of input')
        return self


class Curated(Visual):
    type: Literal['curated']
    category: Literal['PROCESS', 'TIMELINE', 'GENERAL']
    items: list[CuratedItem] = Field(min_length=3, max_length=4)

    @model_validator(mode='after')
    def reviewed_formats(self):
        if len(self.items) != (3 if self.category == 'GENERAL' else 4):
            raise ValueError('Use exactly 3 GENERAL items or 4 PROCESS/TIMELINE items')
        years = [item.year for item in self.items]
        if self.category == 'TIMELINE':
            if any(year is None for year in years) or years != sorted(years):
                raise ValueError('TIMELINE needs four years as text in ascending order')
        elif any(year is not None for year in years):
            raise ValueError('Year only belongs on TIMELINE items')
        return self


VISUAL_TYPES = ('chart', 'photo', 'process', 'curated')
VISUAL_MODELS = {'chart': Chart, 'photo': Photo, 'process': Process, 'curated': Curated}
VISUAL = TypeAdapter(Annotated[Chart | Photo | Process | Curated, Field(discriminator='type')])
