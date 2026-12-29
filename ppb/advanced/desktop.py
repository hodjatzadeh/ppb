"""Desktop workbench: worker threads never touch Tk state."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ppb.advanced.service import Workbench
from ppb.advanced.speech import VOICES


class AdvancedWindow(tk.Toplevel):
    def __init__(self, parent, template, project=None):
        super().__init__(parent)
        self.title('PPB — Speech, research and timed media')
        self.geometry('910x610')
        self.wb = Workbench()
        self.pending = None
        self.protocol('WM_DELETE_WINDOW', self._close)
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True, padx=10, pady=10)
        p = self._tab(tabs, 'Kokoro VoiceGen')
        voice = self._field(p, 'English voice', 'af_heart', choices=tuple(VOICES))
        speed = self._field(p, 'Speed', '1.0')
        output = self._field(p, 'MP3 or WAV destination', 'speech.mp3', save=True)
        script = tk.Text(p, height=7, wrap='word')
        script.pack(fill='both', expand=True, pady=5)
        ttk.Button(p, text='Generate standalone speech', command=lambda: self._submit(
            'voice-generate', output=output.get(), voice=voice.get(), speed=float(speed.get()),
            text=script.get('1.0','end').strip())).pack(anchor='w')
        project_var = self._field(p, 'Optional PPB project', project or '', directory=True)
        only = self._field(p, 'Specific slide IDs (optional, comma-separated)', '')
        ttk.Button(p, text='Generate missing English narration in project', command=lambda: self._submit(
            'voice-project', project=project_var.get(), voice=voice.get(), speed=float(speed.get()),
            slide_ids=[x.strip() for x in only.get().split(',') if x.strip()] or None)).pack(anchor='w')
        p = self._tab(tabs, 'Evidence & private sections')
        db = self._field(p, 'Evidence database', str(Path(project or '.')/'evidence.sqlite3'), save=True)
        doc = self._field(p, 'Local research source', '', browse=True)
        uri = self._field(p, 'Citation URL (optional)', '')
        query = self._field(p, 'Keywords', '')
        section = self._field(p, 'Private section title', '')
        picks = self._field(p, 'Passage IDs (optional, comma-separated)', '')
        ocr = tk.BooleanVar()
        ttk.Checkbutton(p, text='OCR sparse PDF pages in English', variable=ocr).pack(anchor='w')
        actions = ttk.Frame(p); actions.pack(anchor='w')
        for text, fn in (
            ('Index source', lambda: self._submit('evidence-add', db=db.get(), source=doc.get(), uri=uri.get(), ocr=ocr.get())),
            ('Find passages', lambda: self._submit('evidence-search', db=db.get(), query=query.get())),
            ('Save private section', lambda: self._submit('evidence-save', db=db.get(), title=section.get(), query=query.get(),
                picks=[int(x) for x in picks.get().split(',') if x.strip()] or None)),
            ('List research sections', lambda: self._submit('evidence-sections', db=db.get())),
        ):
            ttk.Button(actions, text=text, command=fn).pack(side='left', padx=3)
        p = self._tab(tabs, 'Timed PPTX / MP4')
        source = self._field(p, 'Input XML/JSON (or use project below)', '', browse=True)
        media_project = self._field(p, 'Existing PPB project', project or '', directory=True)
        template = self._field(p, 'PPTX template', template, browse=True)
        assets = self._field(p, 'Assets directory', str(Path(project)/'assets') if project else 'assets', directory=True)
        voices = self._field(p, 'MP3 directory (file source only)', '', directory=True)
        lang = self._field(p, 'Project narration language', 'en', choices=('en','fa'))
        pptx = self._field(p, 'PPTX output (optional)', 'output/timed.pptx', save=True)
        mp4 = self._field(p, 'MP4 output (optional)', 'output/timed.mp4', save=True)
        pdf = self._field(p, 'Static PDF output (optional)', '', save=True)
        ttk.Button(p, text='Build timed media', command=lambda: self._submit('media-build',
                   source=source.get() or None, project=media_project.get() or None, template=template.get(),
                   assets=assets.get(), voice_dir=voices.get() or None, language=lang.get(),
                   pptx=pptx.get() or None, mp4=mp4.get() or None, pdf=pdf.get() or None)).pack(anchor='w')
        p = self._tab(tabs, 'Strategy & pipeline')
        from ppb.authoring.strategy import ROUTES
        topic = self._field(p, 'Presentation topic', '')
        audience = self._field(p, 'Audience', '')
        decision = self._field(p, 'Requested decision', '')
        barrier = self._field(p, 'Primary barrier', 'risk', choices=tuple(ROUTES))
        success = self._field(p, 'Observable success criterion', '')
        queue_db = self._field(p, 'Queue database', str(Path(project or '.')/'pipeline.sqlite3'), save=True)
        candidates = self._field(p, 'Candidate PPTX template', template.get(), browse=True)
        def strategy_inputs():
            return dict(topic=topic.get(),audience=audience.get(),decision=decision.get(),barrier=barrier.get(),
                        success=success.get(),availableRoles=['Slide','Slide2C','SlideCompare'])
        def enqueue_brief(mode):
            self._submit('pipeline-enqueue', db=queue_db.get(), plan=[
                {'port':'strategy.v1','mode':mode,'args':strategy_inputs()},
                {'port':'template.v1','args':{'candidates':[candidates.get()]}}])
        actions = ttk.Frame(p); actions.pack(anchor='w')
        for caption, action in (
            ('Propose brief',lambda:self._submit('strategy-propose',value=strategy_inputs())),
            ('Queue local brief',lambda:enqueue_brief('local')),('Queue AI draft',lambda:enqueue_brief('ai')),
            ('Run / resume FIFO',lambda:self._submit('pipeline-run',db=queue_db.get())),
        ):
            ttk.Button(actions,text=caption,command=action).pack(side='left',padx=3)
        ttk.Label(p,text='Review the result below. Use Automation for a response envelope, approval, or a Content Mix fit.').pack(anchor='w',pady=8)
        p = self._tab(tabs, 'Automation & schemas')
        operation = self._field(p, 'Operation', 'capabilities', choices=tuple(self.wb.operations))
        body = tk.Text(p, height=9, wrap='word'); body.pack(fill='both', expand=True); body.insert('1.0', '{}')
        ttk.Button(p, text='Run JSON operation', command=lambda: self._submit(
            operation.get(), **json.loads(body.get('1.0','end')))).pack(anchor='w')
        self.status = ttk.Label(self, text='Ready'); self.status.pack(anchor='w', padx=10)
        self.log = tk.Text(self, height=10, state='disabled', wrap='word'); self.log.pack(fill='x', padx=10, pady=6)

    def _tab(self, tabs, title):
        tab = ttk.Frame(tabs, padding=8); tabs.add(tab, text=title); return tab

    def _field(self, tab, name, initial, *, browse=False, directory=False, save=False, choices=None):
        row = ttk.Frame(tab); row.pack(fill='x', pady=2)
        var = tk.StringVar(value=initial)
        ttk.Label(row, text=name, width=39).pack(side='left')
        widget = (ttk.Combobox(row, textvariable=var, values=choices, state='readonly') if choices
                  else ttk.Entry(row, textvariable=var))
        widget.pack(side='left', fill='x', expand=True)
        if browse or directory or save:
            pick = filedialog.askdirectory if directory else filedialog.asksaveasfilename if save else filedialog.askopenfilename
            def choose():
                v = pick(parent=self)
                if v:
                    var.set(v)
            ttk.Button(row, text='Browse', command=choose).pack(side='left')
        return var

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror('PPB operation', str(value), parent=self)

    def _submit(self, operation, **values):
        if self.pending is not None:
            self.status.configure(text='An operation is still running')
            return
        self.pending = self.wb.submit(operation, values)
        self.status.configure(text=f'Running {operation}…')
        self.after(100, self._poll)

    def _poll(self):
        if not self.pending.done():
            self.after(100, self._poll)
            return
        try:
            result = self.pending.result()
            self.status.configure(text='Finished — review the result and any diagnostics below')
        except Exception as exc:
            result = {'error':str(exc)}
            self.status.configure(text='Failed — see details below')
        finally:
            self.pending = None
        self.log.configure(state='normal'); self.log.delete('1.0','end')
        self.log.insert('1.0', json.dumps(result, indent=2, ensure_ascii=False)); self.log.configure(state='disabled')

    def _close(self):
        if self.pending is not None:
            self.status.configure(text='Wait for the current operation before closing')
            return
        self.wb.close()
        self.destroy()
