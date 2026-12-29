"""Versioned local project store. Semantic JSON is separate from media and resources."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import sqlite3
from uuid import uuid4

from ppb.serialization.readers import from_dict, read

FOLDERS = ('assets', 'assets/curated', 'media', 'templates', 'output', 'exchange')
SCHEMA = '''
CREATE TABLE document (id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL);
CREATE TABLE resource (kind TEXT, id TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,id));
CREATE TABLE speech (slide_id TEXT, lang TEXT CHECK(lang IN ('en','fa')), text TEXT NOT NULL,
                     PRIMARY KEY(slide_id,lang));
CREATE TABLE recording (id TEXT PRIMARY KEY, lang TEXT NOT NULL, path TEXT NOT NULL, duration_ms INTEGER NOT NULL);
CREATE TABLE assignment (slide_id TEXT, lang TEXT NOT NULL, recording_id TEXT REFERENCES recording(id),
                         start_ms INTEGER, end_ms INTEGER, PRIMARY KEY(slide_id,lang));
PRAGMA user_version=1;
'''
FIELDS = {
    'section': ('title', 'heading', 'attributes'),
    'slide': ('title', 'heading', 'layoutKey', 'referenceIds', 'content', 'attributes'),
    'theme': ('dark_color', 'light_color', 'fonts', 'sizes'),
    'template': ('path',),
}


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}', value):
        raise ValueError('ID must be 1–100 ASCII letters, digits, hyphens or underscores')
    return value


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


class Project:
    """An independent folder. SQLite transactions cover edits to content and metadata."""

    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.db = self.root / 'project.sqlite3'
        if not self.db.is_file():
            raise ValueError(f'Not a PPB project: {self.root}')

    @classmethod
    def create(cls, root, title='Untitled presentation', source=None):
        root = Path(root).expanduser().resolve()
        document = read(source).to_dict() if source else {
            'format': 'ppb.presentation', 'schemaVersion': '1.0.0', 'documentStatus': 'draft',
            'presentation': {'id': 'pres_' + uuid4().hex, 'title': title, 'sections': []}}
        root.mkdir(parents=True, exist_ok=True)
        if any(root.iterdir()):
            raise ValueError('Create PPB projects in a new or empty directory')
        for sub in FOLDERS:
            (root / sub).mkdir(parents=True)
        db = root / 'project.sqlite3'
        db.touch(exist_ok=False)
        project = cls(root)
        with project.connect(verify=False) as cx:
            cx.executescript(SCHEMA)
            cx.execute('INSERT INTO document VALUES (1,?)', (_json(document),))
        return project

    @contextmanager
    def connect(self, verify=True):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            if verify and conn.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise ValueError('Unsupported PPB database version')
            with conn:
                yield conn
        finally:
            conn.close()

    def _load(self, cx):
        return json.loads(cx.execute('SELECT payload FROM document WHERE id=1').fetchone()[0])

    def document(self):
        with self.connect() as cx:
            return self._load(cx)

    def slides(self):
        return [s for section in self.document()['presentation']['sections'] for s in section['slides']]

    def require_slide(self, slide_id):
        if not any(slide['id'] == slide_id for slide in self.slides()):
            raise ValueError(f'Unknown slide: {slide_id}')

    def list(self, kind, section_id=None):
        if kind in ('theme', 'template'):
            with self.connect() as cx:
                return [{'id': row['id'], **json.loads(row['payload'])} for row in cx.execute(
                    'SELECT id,payload FROM resource WHERE kind=? ORDER BY id', (kind,))]
        sections = self.document()['presentation']['sections']
        if kind == 'section':
            return sections
        if kind != 'slide':
            raise ValueError(f'Unknown entity: {kind}')
        return [slide for sec in sections if not section_id or sec['id'] == section_id for slide in sec['slides']]

    def edit(self, kind, action, entity_id, data=None, section_id=None):
        """Apply JSON field patches; stable IDs are immutable and deletion cleans assignments."""
        _id(entity_id)
        data = {} if data is None else data
        if not isinstance(data, dict) or set(data) - set(FIELDS[kind]):
            raise ValueError(f'Allowed {kind} fields: {", ".join(FIELDS[kind])}')
        with self.connect() as cx:
            cx.execute('BEGIN IMMEDIATE')
            if kind in ('template', 'theme'):
                return self._resource(cx, kind, action, entity_id, data)
            doc = self._load(cx)
            sections = doc['presentation']['sections']
            if kind == 'section':
                group = sections
            else:
                parent = next((sec for sec in sections if sec['id'] == section_id), None)
                if parent is None:
                    raise ValueError('Specify an existing --section for slide changes')
                group = parent['slides']
            current = next((x for x in group if x['id'] == entity_id), None)
            if action == 'add':
                ids = {doc['presentation']['id'], *(s['id'] for s in sections),
                       *(s['id'] for sec in sections for s in sec['slides'])}
                if entity_id in ids:
                    raise ValueError(f'Duplicate entity ID: {entity_id}')
                current = {'id': entity_id, 'title': '', **({'slides': []} if kind == 'section' else {'content': []}), **data}
                group.append(current)
            elif current is None:
                raise ValueError(f'Unknown {kind}: {entity_id}')
            elif action == 'edit':
                current.update(data)
            elif action == 'delete':
                group.remove(current)
                ids = [s['id'] for s in current['slides']] if kind == 'section' else [entity_id]
                cx.executemany('DELETE FROM speech WHERE slide_id=?', [(x,) for x in ids])
                cx.executemany('DELETE FROM assignment WHERE slide_id=?', [(x,) for x in ids])
            else:
                raise ValueError(f'Unknown action {action}')
            if action != 'delete' and (not isinstance(current['title'], str) or not current['title'].strip()):
                raise ValueError('Title is required')
            from_dict(doc)  # Reject illegal content types before committing.
            cx.execute('UPDATE document SET payload=? WHERE id=1', (_json(doc),))
            return current

    def _resource(self, cx, kind, action, entity_id, data):
        row = cx.execute('SELECT payload FROM resource WHERE kind=? AND id=?', (kind, entity_id)).fetchone()
        if action == 'add' and row or action in ('edit', 'delete') and not row:
            raise ValueError(f'Conflicting action {action} for {kind} {entity_id}')
        if action == 'delete':
            cx.execute('DELETE FROM resource WHERE kind=? AND id=?', (kind, entity_id))
            return {'id': entity_id}
        value = {**(json.loads(row['payload']) if row else {}), **data}
        if kind == 'template' and 'path' in data:
            from pptx import Presentation
            from ppb.rendering.template import resolve
            source = Path(data['path']).expanduser().resolve()
            resolve(Presentation(source))
            dest = self.root / 'templates' / f'{entity_id}.pptx'
            if source != dest:
                shutil.copyfile(source, dest)
            value['path'] = dest.relative_to(self.root).as_posix()
        if kind == 'template' and not value.get('path'):
            raise ValueError('A template .pptx path is required')
        if kind == 'theme':
            from ppb.rendering.pptx_renderer import SIZE
            for key in ('light_color', 'dark_color'):
                if key in value and not re.fullmatch(r'[\dA-Fa-f]{6}', value[key]):
                    raise ValueError(f'{key} must be a six-digit RGB hex string')
            fonts = value.get('fonts', {})
            sizes = value.get('sizes', {})
            if set(fonts) - {'title', 'heading', 'body'} or any(not isinstance(x, str) or not x.strip() for x in fonts.values()):
                raise ValueError('Fonts must use title, heading and body roles with nonempty family names')
            if any(key not in SIZE or not isinstance(val, (int, float)) or not 6 <= val <= 120 for key,val in sizes.items()):
                raise ValueError('Use an existing size role and 6–120 points')
        cx.execute('INSERT OR REPLACE INTO resource VALUES (?,?,?)', (kind, entity_id, _json(value)))
        return {'id': entity_id, **value}
