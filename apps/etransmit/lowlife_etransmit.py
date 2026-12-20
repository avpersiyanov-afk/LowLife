"""LowLife eTransmit desktop application, Windows x64, CPython 3."""
import ctypes
import os
from pathlib import Path
import queue
import sys
import threading
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'lib'))

from lowlife.i18n import tr
from transfer import STORE, contents, defaults, parse_model, servers, transfer

BG = '#f3f6fa'
INK = '#182d42'
BLUE = '#115dc1'
MUTED = '#50667a'


def background(window, job, done):
    """Only the main thread touches Tk, including when a browser is closed."""
    events = queue.Queue()

    def work():
        try:
            events.put((job(events), None))
        except Exception as error:
            events.put((None, str(error)))

    def poll():
        try:
            value, error = events.get_nowait()
        except queue.Empty:
            window.after(100, poll)
            return
        if callable(value):
            value()
            window.after(100, poll)
        else:
            done(value, error)

    threading.Thread(target=work, daemon=True).start()
    poll()


def browser(parent, model):
    hosts = servers()
    if not hosts:
        messagebox.showerror('Revit Server', tr('Нет серверов в RSN.ini', 'No servers in RSN.ini'))
        return
    try:
        host, *folders, _ = parse_model(model.get())
    except ValueError:
        host, folders = hosts[0], []
    if host not in hosts:
        host, folders = hosts[0], []
    win = tk.Toplevel(parent)
    win.title('Revit Server 2024')
    win.geometry('690x490')
    win.minsize(480, 360)
    win.transient(parent)
    win.grab_set()
    win.columnconfigure(0, weight=1)
    win.rowconfigure(2, weight=1)
    bar = ttk.Frame(win)
    bar.grid(row=0, column=0, sticky='ew', padx=16, pady=14)
    server = ttk.Combobox(bar, values=hosts, state='readonly')
    server.set(host)
    server.pack(side='left')
    path = tk.StringVar()
    ttk.Label(win, textvariable=path).grid(row=1, column=0, sticky='ew', padx=16)
    pane = ttk.Frame(win)
    pane.grid(row=2, column=0, sticky='nsew', padx=16, pady=10)
    tree = ttk.Treeview(pane, columns=('kind',), selectmode='browse')
    tree.heading('#0', text=tr('Название', 'Name'))
    tree.heading('kind', text=tr('Тип', 'Type'))
    tree.column('kind', width=95, stretch=False)
    scroll = ttk.Scrollbar(pane, command=tree.yview)
    scroll.pack(side='right', fill='y')
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(fill='both', expand=True)
    foot = ttk.Frame(win)
    foot.grid(row=3, column=0, sticky='ew', padx=16, pady=(0, 14))
    status = tk.StringVar()
    ttk.Label(foot, textvariable=status).pack(side='left')

    def populate(rows, error):
        server.configure(state='readonly')
        up.configure(state='normal' if folders else 'disabled')
        refresh.configure(state='normal')
        status.set(error or ('' if rows else tr('Папка пуста', 'Empty folder')))
        if error:
            messagebox.showerror('Revit Server', error, parent=win)
        for kind, name in rows or []:
            item = tree.insert('', 'end', text=name, tags=(kind,),
                               values=(tr('Папка', 'Folder') if kind == 'Folders' else 'RVT',))
            if path.get() + name == model.get():
                tree.selection_set(item)
                tree.focus(item)
                tree.see(item)

    def load(event=None):
        if event:
            folders.clear()
        tree.delete(*tree.get_children())
        host = server.get()
        path.set('RSN://' + '/'.join([host] + folders) + '/')
        server.configure(state='disabled')
        up.configure(state='disabled')
        refresh.configure(state='disabled')
        status.set(tr('Загрузка…', 'Loading…'))
        background(win, lambda _: contents(host, folders), populate)

    def choose(event=None):
        if not tree.selection():
            return
        item = tree.item(tree.selection()[0])
        if 'Folders' in item['tags']:
            folders.append(item['text'])
            load()
        else:
            model.set(path.get() + item['text'])
            win.destroy()

    def back():
        folders.pop()
        load()

    up = ttk.Button(bar, text=tr('↑  На уровень выше', '↑  Up'), command=back)
    up.pack(side='left', padx=10)
    refresh = ttk.Button(bar, text=tr('Обновить', 'Refresh'), command=load)
    refresh.pack(side='right')
    ttk.Button(foot, text=tr('Выбрать', 'Select'), command=choose).pack(side='right')
    server.bind('<<ComboboxSelected>>', load)
    tree.bind('<Double-1>', choose)
    tree.bind('<Return>', choose)
    win.bind('<Escape>', lambda _: win.destroy())
    load()


class App:
    def __init__(self, root):
        self.root = root
        root.title('LowLife eTransmit')
        root.configure(bg=BG)
        root.resizable(True, False)
        root.minsize(680, 1)
        root.columnconfigure(0, weight=1)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.option_add('*Font', '{Segoe UI} 10')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TButton', padding=(12, 7), font=('Segoe UI', 10))
        style.configure('TEntry', padding=8)
        style.configure('Treeview', rowheight=29, font=('Segoe UI', 10))
        style.configure('Go.TButton', background=BLUE, foreground='white',
                        font=('Segoe UI', 11, 'bold'), padding=(18, 10))
        style.map('Go.TButton', background=[('active', '#084a99'), ('disabled', MUTED)])
        header = tk.Frame(root, bg=INK)
        header.grid(row=0, column=0, sticky='ew')
        tk.Label(header, text='LowLife  /  eTransmit', font=('Segoe UI', 16, 'bold'),
                 bg=INK, fg='white').pack(side='left', padx=24, pady=16)
        tk.Label(header, text='REVIT  2024', bg=INK, fg='#acd6ff').pack(side='right', padx=24)
        self.model, self.folder = [tk.StringVar(value=v) for v in defaults()]
        self.controls = []
        self.cancel = None
        self.result = None
        body = tk.Frame(root, bg=BG)
        body.grid(row=1, column=0, sticky='ew', padx=24, pady=18)
        body.columnconfigure(0, weight=1)
        for i, (caption, variable, action) in enumerate((
                (tr('Модель на Revit Server', 'Revit Server model'), self.model,
                 lambda: browser(root, self.model)),
                (tr('Папка выгрузки', 'Output folder'), self.folder, self.pick_folder))):
            tk.Label(body, text=caption, bg=BG, fg=INK, font=('Segoe UI', 10, 'bold')).grid(
                row=i*2, column=0, sticky='w', pady=(0, 4))
            entry = ttk.Entry(body, textvariable=variable, width=76)
            entry.grid(row=i*2+1, column=0, sticky='ew', pady=(0, 14))
            entry.after_idle(entry.xview_moveto, 1)
            button = ttk.Button(body, text=tr('Выбрать…', 'Browse…'), command=action)
            button.grid(row=i*2+1, column=1, padx=(10, 0), pady=(0, 14))
            self.controls.extend((entry, button))
        tk.Label(body, bg=BG, fg=MUTED, justify='left', text=tr(
            'Одна модель и отчёт в папке с датой. Без связей и очистки. Рабочие наборы сохраняются.',
            'One model and report in a dated folder. No linked files or cleanup. Worksets are retained.'
        )).grid(row=4, column=0, columnspan=2, sticky='w')
        self.progress = ttk.Progressbar(body, mode='indeterminate')
        self.progress.grid(row=5, column=0, columnspan=2, sticky='ew', pady=(20, 12))
        self.status = tk.StringVar(value=tr('Готово к передаче', 'Ready'))
        tk.Label(body, textvariable=self.status, fg=INK, bg=BG, wraplength=350,
                 justify='left').grid(row=6, column=0, sticky='w')
        buttons = tk.Frame(body, bg=BG)
        buttons.grid(row=6, column=0, columnspan=2, sticky='e')
        self.open = ttk.Button(buttons, text=tr('Открыть папку', 'Open folder'),
                               command=lambda: os.startfile(self.result))
        self.go = ttk.Button(buttons, style='Go.TButton', command=self.start,
                             text=tr('Передать модель', 'Transmit model'))
        self.go.pack(side='right')
        root.bind('<Control-Return>', lambda _: self.start() if not self.cancel else None)

    def pick_folder(self):
        path = filedialog.askdirectory(initialdir=self.folder.get(), parent=self.root)
        if path:
            self.folder.set(os.path.normpath(path))

    def close(self):
        if self.cancel:
            self.start()
            return
        try:
            parse_model(self.model.get().strip())
            if self.folder.get().strip():
                self.save()
        except ValueError:
            pass
        self.root.destroy()

    def save(self):
        return STORE.write(dict(model=self.model.get().strip(), folder=self.folder.get().strip()), notify=False)

    def start(self):
        if self.cancel:
            if messagebox.askyesno('LowLife eTransmit', tr(
                    'Прервать передачу и закрыть фоновый Revit?', 'Stop transfer and close background Revit?')):
                self.cancel.set()
                self.go.configure(state='disabled')
            return
        model, folder = self.model.get().strip(), self.folder.get().strip()
        try:
            parse_model(model)
            if not self.save():
                raise OSError(tr('Не удалось сохранить пути', 'Unable to save paths'))
        except (ValueError, OSError) as exc:
            messagebox.showerror('LowLife eTransmit', str(exc))
            return
        self.open.pack_forget()
        for control in self.controls:
            control.configure(state='disabled')
        self.cancel = threading.Event()
        self.go.configure(text=tr('Отменить', 'Cancel'))
        self.progress.start()
        self.status.set(tr('Подготовка…', 'Preparing…'))

        def job(events):
            def progress(seconds, running):
                label = tr('Передача модели', 'Transmitting') if running else tr('Запуск Revit', 'Starting Revit')
                events.put((lambda: self.status.set('{}  ·  {}:{:02}'.format(label, seconds//60, seconds%60)), None))
            return transfer(model, Path(folder), self.cancel, progress)

        background(self.root, job, self.done)

    def done(self, result, error):
        cancelled = self.cancel.is_set()
        self.cancel = None
        self.progress.stop()
        self.go.configure(text=tr('Передать модель', 'Transmit model'), state='normal')
        for control in self.controls:
            control.configure(state='normal')
        if error:
            self.status.set(tr('Отменено', 'Cancelled') if cancelled else tr('Ошибка передачи', 'Transfer failed'))
            if not cancelled:
                messagebox.showerror('LowLife eTransmit', error)
        else:
            self.result = result
            self.status.set(tr('Модель и отчёт готовы', 'Model and report ready'))
            self.open.pack(side='right', padx=8)


def check_transfer(root):
    """Explicit integration check. Never overwrite the user's destination or preferences."""
    root.withdraw()
    app = App(root)
    target = Path(tempfile.mkdtemp(prefix='LL-check-', dir=Path.home() / 'Documents'))
    try:
        model = app.model.get()
        host, *folders, name = parse_model(model)
        if ('Models', name) not in contents(host, folders):
            raise ValueError(model)
        result = transfer(model, target, threading.Event(), lambda *_: None)
        (target / 'success.txt').write_text(str(result), encoding='utf-8')
    except Exception as error:
        (target / 'failure.txt').write_text(str(error), encoding='utf-8')
        sys.exit(1)
    finally:
        root.destroy()


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    if getattr(sys, 'frozen', False):
        # Do not let Revit inherit the PyInstaller DLL search directory.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    root = tk.Tk()
    if sys.argv[1:] == ['--check-transfer']:
        check_transfer(root)
    else:
        App(root)
        root.mainloop()
