"""Small local GUI using the same import, validation and render functions as the CLI."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from ppb.application.edit import apply_answers
from ppb.application.prepare import prepare
from ppb.application.validate import validate
from ppb.application.voice import make_manifest, mp3_tracks
from ppb.rendering.pptx_renderer import SIZE, build
from ppb.rendering.pdf import export_pdf
from ppb.serialization.readers import read


def main():
    root=tk.Tk(); root.title('PowerPoint Builder — development preview'); root.geometry('860x640')
    frame=ttk.Frame(root,padding=14); frame.pack(fill='both',expand=True)
    frame.columnconfigure(1,weight=1)
    fields={}
    def field(row,label,default='',chooser=None):
        v=tk.StringVar(value=default); fields[label]=v
        ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',pady=3)
        ttk.Entry(frame,textvariable=v).grid(row=row,column=1,sticky='ew',padx=6)
        if chooser:
            def pick():
                value=chooser(parent=root)
                if value: v.set(value)
            ttk.Button(frame,text='Browse',command=pick).grid(row=row,column=2)
    def val(key): return fields[key].get().strip()
    field(0,'Input XML or JSON',chooser=filedialog.askopenfilename)
    field(1,'Template',str(Path('templates/Template.pptx').resolve()),filedialog.askopenfilename)
    field(2,'Output folder',str(Path('output').resolve()),filedialog.askdirectory)
    field(3,'Filled request / AI response',chooser=filedialog.askopenfilename)
    field(4,'MP3 folder (optional)',chooser=filedialog.askdirectory)
    field(5,'Dark text color','20242A'); field(6,'Light text color','FFFFFF')
    for row,key in enumerate(('Title font','Heading font','Body font'),7): field(row,key)
    sizes={k:tk.StringVar(value=str(v)) for k,v in SIZE.items()}
    grid=ttk.LabelFrame(frame,text='Font sizes by template usage (pt)',padding=8); grid.grid(row=10,columnspan=3,sticky='ew',pady=8)
    for i,(key,v) in enumerate(sizes.items()):
        ttk.Label(grid,text=key.replace('_',' ')).grid(row=i//3,column=2*(i%3),padx=4,sticky='w')
        ttk.Entry(grid,textvariable=v,width=6).grid(row=i//3,column=2*(i%3)+1,pady=2)
    field(14,'Photo assets folder (optional)',chooser=filedialog.askdirectory)
    flags=ttk.Frame(frame); flags.grid(row=11,columnspan=3,sticky='w'); scripts=tk.BooleanVar(); require=tk.BooleanVar(); preview=tk.BooleanVar(); visuals=tk.BooleanVar(); pdf=tk.BooleanVar()
    for v,label in ((scripts,'Request missing scripts'),(require,'Require all narration'),(preview,'Draft preview'),(visuals,'Request visuals'),(pdf,'Also export PDF')): ttk.Checkbutton(flags,text=label,variable=v).pack(side='left',padx=5)
    status=tk.StringVar(value='Choose an input to begin.'); ttk.Label(frame,textvariable=status,wraplength=780).grid(row=13,columnspan=3,sticky='w',pady=10)
    def run(action):
        try:
            source=val('Input XML or JSON'); out=Path(val('Output folder')); directory=val('MP3 folder (optional)'); doc=read(source)
            if action=='prepare':
                paths=prepare(source,out,scripts=scripts.get(),visuals=visuals.get()); status.set('\n'.join(str(p) for p in paths)); return
            if action=='apply':
                result=apply_answers(source,val('Filled request / AI response'),out/'resolved.json'); fields['Input XML or JSON'].set(str(result)); status.set(str(result)); return
            if action=='voices':
                manifest=make_manifest(doc,directory or out/'voices',out/'voice_manifest.json')
                status.set('voice_manifest.json: '+manifest['voiceGen']['status']); return
            errors,warnings=validate(doc,strict=not preview.get())
            if errors: raise ValueError('\n'.join(f'{p}: {c}' for p,c in errors))
            if require.get() and not directory: raise ValueError('Select the MP3 folder.')
            tracks,missing=mp3_tracks(doc,directory,require.get()) if directory else ({},[])
            style={'dark_color':val('Dark text color').lstrip('#'),'light_color':val('Light text color').lstrip('#'),'fonts':{key:val(key.title()+' font') for key in ('title','heading','body') if val(key.title()+' font')},'sizes':{key:float(v.get()) for key,v in sizes.items()}}
            path=out/('preview.pptx' if preview.get() else 'presentation.pptx')
            build(doc,val('Template'),path,style=style,tracks=tracks,assets=val('Photo assets folder (optional)') or None)
            status.set(f'{path}\nEmbedded: {len(tracks)}; missing narration: {", ".join(missing) or "none reported"}; warnings: {warnings}')
            if pdf.get(): status.set(status.get()+'\nPDF: '+str(export_pdf(path,path.with_suffix('.pdf'))))
        except Exception as exc: messagebox.showerror('PPB',str(exc),parent=root)
    buttons=ttk.Frame(frame); buttons.grid(row=12,columnspan=3,sticky='w',pady=8)
    for action,label in (('prepare','Prepare input & prompt'),('apply','Apply responses'),('voices','Scan MP3 folder'),('build','Export PowerPoint')):
        ttk.Button(buttons,text=label,command=lambda a=action:run(a)).pack(side='left',padx=4)
    from ppb.desktop_project import ProjectWindow
    ttk.Button(frame, text='Local projects & narration', command=lambda: ProjectWindow(
        root, val('Input XML or JSON'), val('Template'))).grid(row=15, columnspan=3, sticky='w', pady=5)
    from ppb.advanced.desktop import AdvancedWindow
    ttk.Button(frame, text='Kokoro · Evidence · Timed media', command=lambda: AdvancedWindow(root, val('Template'))).grid(row=16, columnspan=3, sticky='w', pady=5)
    root.mainloop()

if __name__=='__main__': main()
