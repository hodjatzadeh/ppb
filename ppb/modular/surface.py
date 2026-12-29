"""One UI/CLI host, scoped to the selected module's named operations."""
import argparse
import inspect
import json
import queue
from pathlib import Path
import sys
from threading import Thread

from ppb.modular.registry import MODULES, inventory


def _dispatch(module, action, args):
    if action not in MODULES[module].actions:
        raise ValueError('Operation is not offered by this module')
    from ppb.advanced.service import Workbench
    workbench = Workbench()
    try:
        return workbench.run(action, args)
    finally:
        workbench.close()


def _panel(module):
    import tkinter as tk
    from tkinter import ttk
    from ppb.advanced.service import Workbench

    workbench = Workbench()
    try:
        signatures = {name: str(inspect.signature(workbench.operations[name])) for name in MODULES[module].actions}
    finally:
        workbench.close()
    root = tk.Tk()
    root.title(f'PPB — {module}')
    root.geometry('800x620')
    ttk.Label(root, text=MODULES[module].purpose).pack(anchor='w', padx=12, pady=10)
    names = MODULES[module].actions
    selected = tk.StringVar(value=names[0])
    combo = ttk.Combobox(root, values=names, state='readonly', textvariable=selected)
    combo.pack(fill='x', padx=12)
    help_text = tk.StringVar(value=signatures[names[0]])
    combo.bind('<<ComboboxSelected>>', lambda _: help_text.set(signatures[selected.get()]))
    ttk.Label(root, textvariable=help_text, wraplength=740).pack(anchor='w', padx=12)
    ttk.Label(root, text='JSON arguments (module help lists named parameters)').pack(anchor='w', padx=12)
    data = tk.Text(root, height=12, wrap='word')
    data.pack(fill='both', expand=True, padx=12); data.insert('1.0', '{}')
    result = tk.Text(root, height=12, wrap='word')
    messages = queue.Queue()

    def run():
        name, raw = selected.get(), data.get('1.0', 'end')
        button.state(['disabled'])

        def work():
            try:
                messages.put(_dispatch(module, name, json.loads(raw)))
            except Exception as exc:
                messages.put({'error': str(exc)})
        Thread(target=work, daemon=False).start()

    def poll():
        try:
            value = messages.get_nowait()
        except queue.Empty:
            pass
        else:
            result.delete('1.0', 'end'); result.insert('1.0', json.dumps(value, ensure_ascii=False, indent=2, default=str))
            button.state(['!disabled'])
        root.after(100, poll)

    button = ttk.Button(root, text='Run operation', command=run)
    button.pack(anchor='w', padx=12, pady=6)
    result.pack(fill='both', expand=True, padx=12, pady=(0,10))
    root.after(100, poll)
    root.mainloop()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='ppb module', description='Module-specific help, JSON command/response, and desktop UI.')
    parser.add_argument('module', choices=MODULES)
    parser.add_argument('action', help='info, ui, or a named module operation')
    parser.add_argument('--args', help='UTF-8 JSON argument object file; omit for {}')
    args = parser.parse_args(argv)
    try:
        if args.action == 'ui':
            _panel(args.module)
            return 0
        if args.action == 'info':
            from ppb.advanced.service import Workbench
            wb = Workbench()
            try:
                response = inventory(args.module)
                response['signatures'] = {name: str(inspect.signature(wb.operations[name]))
                                          for name in MODULES[args.module].actions}
            finally:
                wb.close()
        else:
            values = json.loads(Path(args.args).read_text(encoding='utf-8-sig')) if args.args else {}
            response = _dispatch(args.module, args.action, values)
        print(json.dumps(response, ensure_ascii=False, indent=2, allow_nan=False, default=str))
        return 2 if isinstance(response, dict) and (response.get('errors') or response.get('status') == 'completed_with_errors') else 0
    except Exception as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
