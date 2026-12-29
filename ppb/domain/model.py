from ppb.domain.visuals import Visual
from dataclasses import dataclass, field
from typing import Any
import re, unicodedata

def norm(v: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", (v or "")).strip()).casefold()

def short_heading(v: str) -> str:
    chars=[]
    for word in unicodedata.normalize("NFKC", v or "").split():
        for ch in word:
            if ch.isalnum(): chars.append(ch.upper()); break
    return "".join(chars)

@dataclass
class Paragraph:
    id: str; title: str; text: str; description: str|None=None; link: dict|None=None
    type: str = "paragraph"

@dataclass
class ListBlock:
    id: str; title: str; items: list[str]; ordered: bool=False; description: str|None=None; link: dict|None=None
    type: str = "list"

@dataclass
class Slide:
    id: str; title: str; heading: str|None; content: list[Any]=field(default_factory=list)
    reference_ids: list[str]=field(default_factory=list); presenter_script: str|None=None
    layout_key: str|None=None; attributes: dict=field(default_factory=dict)
    @property
    def short_heading(self): return short_heading(self.heading or "")

@dataclass
class Section:
    id: str; title: str; heading: str|None; slides: list[Slide]=field(default_factory=list); attributes: dict=field(default_factory=dict)
    def index(self):
        out=[]
        for s in self.slides:
            if not out or norm(out[-1]["title"]) != norm(s.title): out.append({"title":s.title,"slideIds":[s.id]})
            else: out[-1]["slideIds"].append(s.id)
        return out

@dataclass
class Reference:
    id: str; title: str; authors: list[str]=field(default_factory=list); year: int|None=None; url: str|None=None; publisher: str|None=None

@dataclass
class Presentation:
    id: str; title: str; heading: str|None; sections: list[Section]
    references: list[Reference]=field(default_factory=list); opening: dict=field(default_factory=lambda:{"enabled":True,"titleMode":"presentation_title"})
    closing: dict=field(default_factory=lambda:{"enabled":True,"title":"Thank You"}); attributes: dict=field(default_factory=dict); document_status: str="draft"
    def to_dict(self):
        def block(b):
            if isinstance(b, Visual): return b.model_dump()
            d={"id":b.id,"type":b.type,"title":b.title}
            if b.type=="paragraph": d.update(text=b.text)
            else: d.update(items=b.items,ordered=b.ordered)
            for k in ("description","link"):
                if getattr(b,k,None) is not None: d[k]=getattr(b,k)
            return d
        return {"format":"ppb.presentation","schemaVersion":"1.0.0","documentStatus":self.document_status,"presentation":{"id":self.id,"title":self.title,"heading":self.heading,"attributes":self.attributes,"sections":[{"id":x.id,"title":x.title,"heading":x.heading,"attributes":x.attributes,"slides":[{"id":s.id,"title":s.title,"heading":s.heading,"attributes":s.attributes,"referenceIds":s.reference_ids,"layoutKey":s.layout_key,"content":[block(b) for b in s.content],**({"presenterScript":s.presenter_script} if s.presenter_script else {})} for s in x.slides]} for x in self.sections]},"opening":self.opening,"references":{"title":"References","items":[r.__dict__ for r in self.references]},"closing":self.closing}
