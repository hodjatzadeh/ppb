"""Disk-backed, source-located evidence retrieval; no whole-book prompt is needed."""
from contextlib import closing
import csv
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from ppb.advanced.runtime import tool

MAX_FILE = 256 * 1024 * 1024
SCHEMA = '''
CREATE TABLE IF NOT EXISTS source (id TEXT PRIMARY KEY, name TEXT, uri TEXT, sha256 TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS passage USING fts5(source_id UNINDEXED, locator UNINDEXED, text, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS section (id TEXT PRIMARY KEY, title TEXT NOT NULL, query TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS selection (section_id TEXT, passage_id INTEGER, note TEXT NOT NULL,
                                      PRIMARY KEY(section_id,passage_id));
'''
FORMATS = ('.pdf', '.docx', '.pptx', '.xlsx', '.epub', '.odt', '.rtf', '.html', '.htm', '.txt', '.md', '.csv', '.tsv', '.rst')


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, _):
        if tag in ('script', 'style'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip:
            self.skip -= 1
        if tag in ('p', 'div', 'li', 'td', 'h1', 'h2', 'h3', 'section'):
            self.parts.append('\n')

    def handle_data(self, text):
        if not self.skip:
            self.parts.append(text)


def _lines(path):
    # Detect a supported encoding with a streaming validation pass.
    for encoding in ('utf-8-sig', 'cp1256'):
        try:
            with path.open(encoding=encoding) as stream:
                while stream.read(65536):
                    pass
        except UnicodeError:
            continue
        return path.open(encoding=encoding)
    raise ValueError('Unsupported text encoding; save a UTF-8 copy')


def units(path, ocr=False):
    """Yield bounded, stable locator/text units. OCR is opt-in and page-specific."""
    ext = path.suffix.lower()
    if ext == '.pdf':
        from pypdf import PdfReader
        with path.open('rb') as handle, TemporaryDirectory(prefix='ppb-ocr-') as tmp:
            pdf = PdfReader(handle)
            for n, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ''
                loc = f'page {n}'
                if ocr and sum(c.isalnum() for c in text) < 12:
                    prefix = Path(tmp) / 'page'
                    tool('pdftoppm', '-r', '170', '-f', n, '-l', n, '-png', '-singlefile', path, prefix, timeout=60)
                    text = tool('tesseract', prefix.with_suffix('.png'), 'stdout', '-l', 'eng', timeout=45).decode('utf-8')
                    loc += ' (OCR)'
                yield loc, text
    elif ext == '.docx':
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        doc = Document(path)
        for n, elem in enumerate(doc.element.body, 1):
            kind = elem.tag.rsplit('}', 1)[-1]
            if kind == 'p':
                yield f'body block {n} (paragraph)', Paragraph(elem, doc).text
            elif kind == 'tbl':
                for j, row in enumerate(Table(elem, doc).rows, 1):
                    yield f'body block {n}, table row {j}', ' | '.join(c.text for c in row.cells)
    elif ext == '.pptx':
        from pptx import Presentation
        for n, slide in enumerate(Presentation(path).slides, 1):
            yield f'slide {n}', '\n'.join(s.text for s in slide.shapes if s.has_text_frame)
    elif ext == '.xlsx':
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            for sheet in book:
                for n, row in enumerate(sheet.values, 1):
                    yield f'{sheet.title}, row {n}', ' | '.join(str(x) for x in row if x is not None)
        finally:
            book.close()
    elif ext in ('.epub', '.odt', '.rtf'):
        with TemporaryDirectory(prefix='ppb-text-') as folder:
            dest = Path(folder) / 'converted.txt'
            tool('pandoc', '-t', 'plain', '--wrap=none', '-o', dest, path)
            with dest.open(encoding='utf-8') as stream:
                for n, line in enumerate(stream, 1):
                    yield f'converted text line {n}', line
    elif ext in ('.html', '.htm'):
        parser = _HTMLText()
        with _lines(path) as stream:
            for block in iter(lambda: stream.read(65536), ''):
                parser.feed(block)
        parser.close()
        for n, line in enumerate(''.join(parser.parts).splitlines(), 1):
            yield f'HTML text line {n}', line
    elif ext in ('.csv', '.tsv'):
        with _lines(path) as stream:
            for n, row in enumerate(csv.reader(stream, delimiter=',' if ext == '.csv' else '\t'), 1):
                yield f'row {n}', ' | '.join(row)
    else:
        with _lines(path) as stream:
            for n, line in enumerate(stream, 1):
                yield f'line {n}', line


def _passages(units_):
    """Combine several adjacent units to preserve context; never cross a PDF page."""
    pending = []
    length = 0
    for locator, text in units_:
        words = re.sub(r'\s+', ' ', text).strip()
        pieces = [m.group() for m in re.finditer(r'.{1,1050}(?:\s|$)|.{1,1050}', words)]
        for i, part in enumerate(pieces, 1):
            label = f'{locator}, part {i}' if len(pieces) > 1 else locator
            if pending and (length + len(part) > 1400 or locator.startswith('page ') or
                            pending[0][0].split(',')[0] != label.split(',')[0] and 'row ' in label):
                yield pending[0][0], pending[-1][0], ' '.join(p[1] for p in pending)
                pending, length = [], 0
            pending.append((label, part.strip()))
            length += len(part) + 1
    if pending:
        yield pending[0][0], pending[-1][0], ' '.join(p[1] for p in pending)


class Evidence:
    """Separate research database. No passage is implicitly added to a slide or prompt."""
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as cx:
            try:
                cx.executescript(SCHEMA)
            except sqlite3.OperationalError as exc:
                raise RuntimeError('PPB evidence requires SQLite with FTS5 enabled') from exc

    @classmethod
    def existing(cls, path):
        """Open a previously indexed database without creating tables."""
        root = Path(path)
        if not root.is_file():
            raise ValueError('Index research sources before scheduling retrieval')
        instance = cls.__new__(cls)
        instance.path = root
        return instance

    def _connect(self):
        cx = sqlite3.connect(self.path, timeout=20)
        cx.row_factory = sqlite3.Row
        return cx

    def ingest(self, path, uri='', ocr=False):
        path = Path(path)
        if path.suffix.lower() not in FORMATS or not path.is_file() or path.stat().st_size > MAX_FILE:
            raise ValueError(f'Supply a supported file under 256 MiB: {", ".join(FORMATS)}')
        digest = sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        # Same bytes may be indexed differently with OCR or a different citation URI.
        content_hash = digest.hexdigest()
        key = sha256(json.dumps([content_hash, uri, ocr]).encode()).hexdigest()
        with closing(self._connect()) as cx, cx:
            cx.execute('BEGIN IMMEDIATE')
            if cx.execute('SELECT 1 FROM source WHERE id=?', (key,)).fetchone():
                return {'sourceId': key, 'reused': True}
            cx.execute('INSERT INTO source VALUES (?,?,?,?)', (key, path.name, uri, content_hash))
            count = 0
            for first, last, text in _passages(units(path, ocr)):
                if count >= 200_000:
                    raise ValueError('Source exceeds 200,000 passages; split it into volumes')
                loc = first if first == last else f'{first} – {last}'
                cx.execute('INSERT INTO passage(source_id,locator,text) VALUES (?,?,?)', (key, loc, text))
                count += 1
            if not count:
                raise ValueError('No searchable text was extracted; enable OCR for scanned PDFs')
        return {'sourceId': key, 'passages': count, 'reused': False}

    def find(self, query, limit=8):
        tokens = list(dict.fromkeys(re.findall(r'[^\W_]+', query, re.UNICODE)))[:24]
        if not tokens or type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError('Use a keyword query and a result count of 1–50')
        terms = ' OR '.join(f'"{token[:80]}"' for token in tokens)
        with closing(self._connect()) as cx:
            return [dict(x) for x in cx.execute('''SELECT p.rowid AS passageId, s.name, s.uri, s.id AS sourceId,
                p.locator, p.text, bm25(passage) AS rank FROM passage p JOIN source s ON p.source_id=s.id
                WHERE passage MATCH ? ORDER BY rank, p.rowid LIMIT ?''', (terms, limit))]

    def save(self, title, query, picks=None, note=''):
        if not title.strip() or len(title) > 160:
            raise ValueError('Use a research section title of 1–160 characters')
        ids = [row['passageId'] for row in self.find(query)] if picks is None else picks
        if not ids or len(ids) > 50 or any(type(i) is not int or i < 1 for i in ids):
            raise ValueError('Select 1–50 existing passage IDs')
        key = uuid4().hex
        with closing(self._connect()) as cx, cx:
            cx.execute('INSERT INTO section VALUES (?,?,?)', (key, title, query))
            for i in dict.fromkeys(ids):
                if not cx.execute('SELECT 1 FROM passage WHERE rowid=?', (i,)).fetchone():
                    raise ValueError(f'Unknown passage ID: {i}')
                cx.execute('INSERT INTO selection VALUES (?,?,?)', (key, i, note))
        return {'id': key, 'visibility': 'research-only', 'count': len(set(ids))}

    def sections(self):
        with closing(self._connect()) as cx:
            rows = [dict(row) for row in cx.execute('SELECT * FROM section ORDER BY rowid')]
            for row in rows:
                row['visibility'] = 'research-only'
                row['passages'] = [dict(x) for x in cx.execute('''SELECT p.rowid AS passageId,s.name,s.uri,s.id AS sourceId,
                    p.locator,p.text,a.note FROM selection a JOIN passage p ON a.passage_id=p.rowid
                    JOIN source s ON p.source_id=s.id WHERE a.section_id=? ORDER BY a.rowid''', (row['id'],))]
            return rows
