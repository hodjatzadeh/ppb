"""Research collection and notes, independent of strategy, rendering and queue."""
from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from ppb.advanced.evidence import Evidence


class Note(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=220)
    text: str = Field(min_length=1, max_length=3000)
    kind: Literal['observation', 'inference', 'hypothesis', 'gap']
    passageIds: list[int] = Field(default_factory=list, max_length=12)


class Research:
    """Use the original evidence index in-place; research never auto-enters a deck."""
    def __init__(self, db):
        self.db = Path(db)
        self.index = Evidence(self.db)
        with closing(self._connect()) as cx, cx:
            cx.executescript('''CREATE TABLE IF NOT EXISTS research_note (
              id TEXT PRIMARY KEY, question TEXT NOT NULL, text TEXT NOT NULL, kind TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS research_citation (note_id TEXT NOT NULL REFERENCES research_note(id),
              passage_id INTEGER NOT NULL, PRIMARY KEY(note_id, passage_id));''')

    def _connect(self):
        cx = sqlite3.connect(self.db, timeout=20)
        cx.row_factory = sqlite3.Row
        cx.execute('PRAGMA foreign_keys=ON')
        return cx

    def collect(self, path, uri='', ocr=False):
        return self.index.ingest(path, uri, ocr)

    def find(self, query, limit=8):
        return self.index.find(query, limit)

    def add_note(self, value):
        note = Note.model_validate(value)
        if note.kind == 'observation' and not note.passageIds:
            raise ValueError('An observation requires at least one source passage')
        key = uuid4().hex
        with closing(self._connect()) as cx, cx:
            cx.execute('BEGIN IMMEDIATE')
            cx.execute('INSERT INTO research_note VALUES (?,?,?,?)', (key,note.question,note.text,note.kind))
            for pid in dict.fromkeys(note.passageIds):
                if not cx.execute('SELECT 1 FROM passage WHERE rowid=?',(pid,)).fetchone():
                    raise ValueError(f'Unknown passage {pid}')
                cx.execute('INSERT INTO research_citation VALUES (?,?)',(key,pid))
        return {'noteId':key, 'visibility':'research-only'}

    def notes(self, limit=30):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Note limit is 1–100')
        with closing(self._connect()) as cx:
            rows = [dict(r) for r in cx.execute('SELECT * FROM research_note ORDER BY rowid DESC LIMIT ?', (limit,))]
            for row in rows:
                row['citations'] = [dict(x) for x in cx.execute('''SELECT p.rowid AS passageId,p.locator,
                    s.id AS sourceId,s.uri,s.name,s.sha256 FROM research_citation c
                    JOIN passage p ON p.rowid=c.passage_id JOIN source s ON s.id=p.source_id
                    WHERE c.note_id=? ORDER BY c.rowid''',(row['id'],))]
        return {'visibility':'research-only','notes':rows}
