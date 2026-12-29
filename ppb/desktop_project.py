"""Tkinter project and narration controls over the same functions exposed via CLI."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ppb.application import narration as voice
from ppb.application.project_build import build_project
from ppb.storage.project import FIELDS, Project


class ProjectWindow(tk.Toplevel):
    def __init__(self, parent, input_path, template_path):
        super().__init__(parent)
        self.title('PPB — Local project and narration')
        self.geometry('900x740')
        self.project = None
        self.player = None
        self.template_path = template_path
        self.protocol('WM_DELETE_WINDOW', self.close)
        toolbar = ttk.Frame(self, padding=8); toolbar.pack(fill='x')
        self.folder = tk.StringVar(value='No PPB project open')
        self.source = tk.StringVar(value=input_path)
        ttk.Button(toolbar, text='New project', command=self.new).pack(side='left')
        ttk.Button(toolbar, text='Open project', command=self.open).pack(side='left')
        ttk.Button(toolbar, text='Advanced workbench', command=self.advanced).pack(side='left')
        ttk.Label(toolbar, textvariable=self.folder).pack(side='left', padx=8)
        source = ttk.Frame(self, padding=(8, 0)); source.pack(fill='x')
        ttk.Label(source, text='Optional new-project input XML or JSON').pack(side='left')
        ttk.Entry(source, textvariable=self.source).pack(side='left', fill='x', expand=True, padx=6)
        ttk.Button(source, text='Browse', command=lambda: self.pick(self.source)).pack(side='left')
        tabs = ttk.Notebook(self); tabs.pack(fill='both', expand=True, padx=8, pady=6)
        self._entities(self.tab(tabs, 'Slides & resources'))
        self._scripts(self.tab(tabs, 'Bilingual speech'))
        self._audio(self.tab(tabs, 'Recordings & ranges'))
        self._export(self.tab(tabs, 'Build & diagnostics'))
        self.log = tk.Text(self, height=10, wrap='word', state='disabled'); self.log.pack(fill='x', padx=8, pady=(0, 8))

    def advanced(self):
        from ppb.advanced.desktop import AdvancedWindow
        AdvancedWindow(self, self.template_path, str(self.project.root) if self.project else None)

    @staticmethod
    def tab(tabs, title):
        page = ttk.Frame(tabs, padding=10); tabs.add(page, text=title); return page

    def run(self, callback):
        try:
            result = callback()
            self.log.configure(state='normal'); self.log.delete('1.0', 'end')
            self.log.insert('1.0', json.dumps(result, ensure_ascii=False, indent=2, default=str))
            self.log.configure(state='disabled')
        except Exception as exc:
            messagebox.showerror('PPB', str(exc), parent=self)

    def require(self):
        if self.project is None:
            raise ValueError('Create or open a PPB project first')
        return self.project

    def pick(self, variable, directory=False):
        chooser = filedialog.askdirectory if directory else filedialog.askopenfilename
        name = chooser(parent=self)
        if name: variable.set(name)

    def new(self):
        folder = filedialog.askdirectory(parent=self, title='Select an empty project directory')
        if folder:
            self.run(lambda: self.use(Project.create(folder, source=self.source.get().strip() or None)))

    def open(self):
        folder = filedialog.askdirectory(parent=self)
        if folder: self.run(lambda: self.use(Project(folder)))

    def use(self, project):
        with project.connect(): pass
        self.project = project
        self.folder.set(str(project.root))
        self.refresh()
        return {'project': str(project.root), 'slides': len(project.slides())}

    @staticmethod
    def line(page, row, label, variable, choices=None):
        page.columnconfigure(1, weight=1)
        ttk.Label(page, text=label).grid(row=row, column=0, sticky='w', pady=3)
        if choices is None:
            entry = ttk.Entry(page, textvariable=variable)
        else:
            entry = ttk.Combobox(page, textvariable=variable, values=choices, state='readonly')
        entry.grid(row=row, column=1, sticky='ew', padx=6)
        return entry

    def button(self, page, row, col, text, callback):
        ttk.Button(page, text=text, command=lambda: self.run(callback)).grid(row=row, column=col, sticky='w', pady=4)

    def _entities(self, page):
        self.kind = tk.StringVar(value='slide'); self.entity = tk.StringVar(); self.section = tk.StringVar()
        self.line(page, 0, 'Entity type', self.kind, tuple(FIELDS))
        self.line(page, 1, 'Stable ID', self.entity)
        self.line(page, 2, 'Parent section ID (for slide changes)', self.section)
        ttk.Label(page, text='Edit/add payload (JSON object). Use Fields to list the allowed keys.').grid(row=3, columnspan=2, sticky='w')
        self.patch = tk.Text(page, height=8); self.patch.insert('1.0', '{"title": "New slide"}')
        self.patch.grid(row=4, columnspan=2, sticky='nsew'); page.rowconfigure(4, weight=1)
        self.button(page, 5, 0, 'Fields', lambda: FIELDS[self.kind.get()]); self.button(page, 5, 1, 'List', lambda: self.require().list(self.kind.get(), self.section.get() or None))
        self.button(page, 6, 0, 'Add', lambda: self.edit('add')); self.button(page, 6, 1, 'Save edits', lambda: self.edit('edit'))
        self.button(page, 7, 0, 'Delete', lambda: self.edit('delete'))

    def edit(self, action):
        if action == 'delete' and not messagebox.askyesno('PPB', 'Delete this entry?', parent=self):
            return {'cancelled': True}
        data = json.loads(self.patch.get('1.0', 'end')) if action != 'delete' else None
        result = self.require().edit(self.kind.get(), action, self.entity.get(), data, self.section.get() or None)
        self.refresh()
        return result

    def _scripts(self, page):
        self.script_lang = tk.StringVar(value='fa')
        self.line(page, 0, 'Source / import language', self.script_lang, ('en', 'fa'))
        ttk.Label(page, text='Paste a whole presenter speech below. Prompt export does not send it to any service.').grid(row=1, columnspan=2, sticky='w')
        self.speech = tk.Text(page, height=10, wrap='word'); self.speech.grid(row=2, columnspan=2, sticky='nsew'); page.rowconfigure(2, weight=1)
        self.button(page, 3, 0, 'Save mapping prompt', lambda: self.prompt(False))
        self.button(page, 3, 1, 'Save Persian → English prompt', lambda: self.prompt(True))
        self.button(page, 4, 0, 'Import script JSON', self.import_script)
        self.button(page, 4, 1, 'Show stored scripts', lambda: voice.scripts(self.require(), self.script_lang.get()))
        self.button(page, 5, 0, 'Export voice text parts (≤4,950)', self.chunks)

    def prompt(self, translate):
        text = voice.whole_speech_prompt(self.require(), self.script_lang.get(), self.speech.get('1.0', 'end'), translate)
        name = filedialog.asksaveasfilename(parent=self, defaultextension='.txt')
        if not name: return None
        Path(name).write_text(text, encoding='utf-8'); return {'prompt': name}

    def import_script(self):
        name = filedialog.askopenfilename(parent=self, filetypes=[('JSON', '*.json')])
        if name:
            return {'imported': voice.import_scripts(self.require(), self.script_lang.get(), json.loads(Path(name).read_text(encoding='utf-8')))}

    def chunks(self):
        p = self.require()
        path = filedialog.askdirectory(parent=self, initialdir=p.root / 'exchange')
        return voice.export_exchange(p, self.script_lang.get(), path) if path else None

    def _audio(self, page):
        self.audio_lang = tk.StringVar(value='en'); self.record_id = tk.StringVar(); self.new_id = tk.StringVar(value='recording_1')
        self.slide_id = tk.StringVar(); self.start = tk.StringVar(value='0'); self.end = tk.StringVar()
        self.manifest = tk.StringVar(); self.audio_dir = tk.StringVar()
        self.line(page, 0, 'Voice language', self.audio_lang, ('en', 'fa')).bind('<<ComboboxSelected>>', lambda _: self.refresh())
        self.line(page, 1, 'New recording ID (for import/join)', self.new_id)
        self.record_picker = self.line(page, 2, 'Recording ID (saved)', self.record_id, ())
        self.slide_picker = self.line(page, 3, 'Slide ID', self.slide_id, ())
        self.line(page, 4, 'Start in seconds', self.start)
        self.line(page, 5, 'End in seconds (blank = recording end)', self.end)
        self.line(page, 6, 'Chunk manifest JSON', self.manifest)
        self.line(page, 7, 'Returned MP3 folder', self.audio_dir)
        ttk.Button(page, text='Browse', command=lambda: self.pick(self.manifest)).grid(row=6, column=2)
        ttk.Button(page, text='Browse', command=lambda: self.pick(self.audio_dir, True)).grid(row=7, column=2)
        self.button(page, 8, 0, 'Import single MP3', self.import_mp3); self.button(page, 8, 1, 'Join manifest parts', self.join)
        self.button(page, 9, 0, 'Play range', self.play); self.button(page, 9, 1, 'Stop playback', self.stop)
        self.button(page, 10, 0, 'Assign range to slide', self.assign)
        self.button(page, 10, 1, 'List assignments', lambda: voice.assignments(self.require()))
        self.button(page, 11, 0, 'Scan folder by slide ID', self.scan)
        self.button(page, 11, 1, 'Clear assignment', lambda: voice.unassign(self.require(), self.slide_id.get(), self.audio_lang.get()))
        self.record_picker.bind('<<ComboboxSelected>>', lambda _: self.run(lambda: [r for r in voice.recordings(self.require()) if r['id'] == self.record_id.get()]))

    def refresh(self):
        if not self.project: return
        rows = voice.recordings(self.project)
        self.record_picker['values'] = [r['id'] for r in rows if r['lang'] == self.audio_lang.get()]
        if self.record_id.get() not in self.record_picker['values']: self.record_id.set('')
        self.slide_picker['values'] = [s['id'] for s in self.project.slides()]
        if self.slide_id.get() not in self.slide_picker['values']: self.slide_id.set('')
        self.template_picker['values'] = ('', *[x['id'] for x in self.project.list('template')])
        self.theme_picker['values'] = ('', *[x['id'] for x in self.project.list('theme')])

    def import_mp3(self):
        p = self.require()
        name = filedialog.askopenfilename(parent=self, filetypes=[('MP3', '*.mp3')])
        if name:
            result = voice.import_recording(p, self.new_id.get(), self.audio_lang.get(), name)
            self.refresh(); return result

    def join(self):
        result = voice.join_parts(self.require(), self.new_id.get(), self.manifest.get(), self.audio_dir.get())
        self.audio_lang.set(result['language']); self.refresh(); self.record_id.set(result['id']); return result

    def scan(self):
        if not self.audio_dir.get(): raise ValueError('Choose an MP3 folder')
        result = voice.scan_slide_recordings(self.require(), self.audio_lang.get(), self.audio_dir.get())
        self.refresh(); return result

    def bounds(self):
        return round(float(self.start.get())*1000), round(float(self.end.get())*1000) if self.end.get().strip() else None

    def play(self):
        self.stop()
        self.player = voice.audition(self.require(), self.record_id.get(), *self.bounds())
        return {'playing': self.record_id.get()}

    def stop(self):
        if self.player and self.player.poll() is None:
            self.player.terminate()
            try: self.player.wait(timeout=1)
            except Exception: self.player.kill(); self.player.wait()
        self.player = None
        return {'playing': False}

    def assign(self):
        return voice.assign(self.require(), self.slide_id.get(), self.audio_lang.get(), self.record_id.get(), *self.bounds())

    def _export(self, page):
        self.build_lang = tk.StringVar(value='en'); self.build_theme = tk.StringVar(); self.build_template = tk.StringVar()
        self.require_audio = tk.BooleanVar(); self.with_pdf = tk.BooleanVar()
        self.template_picker = self.line(page, 0, 'Registered template (or main window template)', self.build_template, ())
        self.theme_picker = self.line(page, 1, 'Registered theme (optional)', self.build_theme, ())
        self.line(page, 2, 'Speaker notes and audio language', self.build_lang, ('en', 'fa'))
        ttk.Checkbutton(page, text='Flag missing recordings as errors', variable=self.require_audio).grid(row=3, column=0, sticky='w')
        ttk.Checkbutton(page, text='Also export exact-size PDF', variable=self.with_pdf).grid(row=4, column=0, sticky='w')
        self.button(page, 5, 0, 'Build with slide-level diagnostics', self.build)

    def build(self):
        selected = self.build_template.get() or None
        result = build_project(self.require(), template_id=selected, template_path=self.template_path if not selected else None,
                               theme_id=self.build_theme.get() or None, lang=self.build_lang.get(), require_voices=self.require_audio.get())
        if self.with_pdf.get():
            from ppb.rendering.pdf import export_pdf
            try:
                result['pdf'] = str(export_pdf(result['output'], Path(result['output']).with_suffix('.pdf')))
            except Exception as exc:
                result['pdfError'] = str(exc)
        return result

    def close(self):
        self.stop(); self.destroy()
