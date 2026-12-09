"""Local desktop UI. All source data stays on the computer."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import tempfile, threading, queue, json, math
from PIL import Image, ImageTk
import core

MODES={'Исходная техника':'original','Полный крест':'cross','Бисер /':'bead/','Бисер \\':'bead\\','Полукрест /':'half/','Полукрест \\':'half\\'}
FIELDS=[('count_x','Каунт X',14),('count_y','Каунт Y',14),('diameter','Диаметр отверстий, мм',1),('thickness','Толщина, мм',1),('outer','Внешнее поле, мм',2.5),('inner','Внутреннее поле, мм',1.5),('outer_smooth','Сглаживание внешнее, мм',.55),('inner_smooth','Сглаживание внутреннее, мм',.55),('min_area','Мин. площадь выреза, мм²',5),('min_radius','Мин. радиус выреза, мм',.55)]
def translate_warning(w):
    if w.startswith('Original bead direction'):return 'Направление исходного бисера принято условно; проверьте авторскую инструкцию.'
    if 'large ornaments: footprint only' in w:return w.split(' ')[0]+' крупных украшений: только контур, проколы требуют ручной проверки.'
    if w.startswith('Manual puncture edits'):return 'Ручные изменения проколов: проверьте соответствие стежкам и инструкции.'
    if w.startswith('Thin edge clearance'):return 'Тонкий запас материала у края. Нужен физический тест.'
    if w.startswith('Thin/overlapping'):return 'Тонкие или пересекающиеся перемычки между отверстиями. Нужен физический тест.'
    if w.startswith('Base not connected'):return 'Основа не является единой деталью после перфорации.'
    if 'holes not fully contained' in w:return w.split(' ')[0]+' отверстий выходят за границу основы.'
    if w.startswith('Knot at '):return w.replace('Knot at','Узелок').replace('off grid','вне сетки').replace('free grid point','свободный узел сетки').replace('verify and add puncture manually if needed.','проверьте или используйте адаптацию узелков.')
    return w
class Studio:
    def __init__(self, root):
        self.root=root; root.title('Embroidery Base Studio 0.2 • локальная версия'); root.geometry('1280x800'); root.minsize(850,600)
        self.pattern=None; self.source=None; self.result=None; self.image=None; self.photo=None; self.busy=False; self.dirty=True; self.events=queue.Queue(); self.temp=tempfile.TemporaryDirectory(); self.zoom=1.; self.excluded=[]; self.extra={}; self.palette_vars={}; self.large_vars={}; self.mutating=False
        style=ttk.Style(); style.configure('Title.TLabel',font=('Segoe UI',17,'bold')); style.configure('TButton',padding=6)
        top=ttk.Frame(root,padding=12); top.pack(fill='x'); ttk.Label(top,text='Embroidery Base Studio',style='Title.TLabel').pack(side='left'); ttk.Button(top,text='Открыть OXS',command=self.open).pack(side='left',padx=15); ttk.Button(top,text='Открыть настройки',command=self.load_config).pack(side='left'); ttk.Button(top,text='Сохранить настройки',command=self.save_config).pack(side='left',padx=5); self.filelabel=ttk.Label(top,text='Схема не загружена');self.filelabel.pack(side='left',padx=12)
        pane=ttk.Panedwindow(root,orient='horizontal');pane.pack(fill='both',expand=True,padx=12,pady=(0,8)); left=ttk.Frame(pane,width=330);right=ttk.Frame(pane);pane.add(left,weight=0);pane.add(right,weight=1)
        tabs=ttk.Notebook(left);tabs.pack(fill='both',expand=True); settings=ttk.Frame(tabs,padding=10);tabs.add(settings,text='Основа'); self.material=ttk.Frame(tabs,padding=8);tabs.add(self.material,text='Техника'); cuts=ttk.Frame(tabs,padding=8);tabs.add(cuts,text='Вырезы')
        self.vars={}; self.link=tk.BooleanVar(value=True); self.cut=tk.BooleanVar(value=True); self.diag=tk.StringVar(value='/')
        for i,(key,label,default) in enumerate(FIELDS):
            ttk.Label(settings,text=label).grid(row=i,column=0,sticky='w',pady=4); v=tk.StringVar(value=str(default));self.vars[key]=v;ttk.Entry(settings,textvariable=v,width=9).grid(row=i,column=1,padx=5);v.trace_add('write',lambda *a,k=key:self.changed(k))
        ttk.Checkbutton(settings,text='Одинаковый каунт X/Y',variable=self.link,command=lambda:self.changed('count_x')).grid(row=10,columnspan=2,sticky='w',pady=5);ttk.Checkbutton(settings,text='Внутренние вырезы',variable=self.cut,command=self.mark_dirty).grid(row=11,columnspan=2,sticky='w');ttk.Button(settings,text='Стандартные параметры',command=self.reset).grid(row=12,columnspan=2,sticky='ew',pady=10)
        ttk.Label(cuts,text='Выберите вырезы, которые нужно закрыть.\nНомера меняются при изменении геометрии.',wraplength=300).pack(anchor='w'); self.cutlist=tk.Listbox(cuts,selectmode='multiple',exportselection=False);self.cutlist.pack(fill='both',expand=True,pady=6);self.cutlist.bind('<<ListboxSelect>>',self.cut_changed)
        self.updatebtn=ttk.Button(left,text='Пересчитать основу',command=self.calculate);self.updatebtn.pack(fill='x',pady=5);self.exportbtn=ttk.Button(left,text='Экспорт основы и задника…',command=self.export,state='disabled');self.exportbtn.pack(fill='x');self.stl=tk.BooleanVar(value=False);ttk.Checkbutton(left,text='Включить STL (может быть медленно)',variable=self.stl).pack(anchor='w',pady=5)
        bar=ttk.Frame(right);bar.pack(fill='x');ttk.Label(bar,text='Превью: основа • вышивка • номера вырезов').pack(side='left');ttk.Button(bar,text='−',command=lambda:self.scale(.8)).pack(side='right');ttk.Button(bar,text='+',command=lambda:self.scale(1.25)).pack(side='right');ttk.Button(bar,text='Вписать',command=self.fit).pack(side='right');
        view=ttk.Frame(right);view.pack(fill='both',expand=True);view.rowconfigure(0,weight=1);view.columnconfigure(0,weight=1);self.canvas=tk.Canvas(view,bg='#f0f2f0',highlightthickness=0);self.canvas.grid(row=0,column=0,sticky='nsew');ys=ttk.Scrollbar(view,orient='vertical',command=self.canvas.yview);ys.grid(row=0,column=1,sticky='ns');xs=ttk.Scrollbar(view,orient='horizontal',command=self.canvas.xview);xs.grid(row=1,column=0,sticky='ew');self.canvas.configure(xscrollcommand=xs.set,yscrollcommand=ys.set);self.canvas.create_text(30,30,anchor='nw',text='Откройте схему OXS, чтобы начать.',font=('Segoe UI',14));
        self.metrics=ttk.Label(right,text='');self.metrics.pack(fill='x',pady=5);self.warn=tk.Text(right,height=5,wrap='word',font=('Segoe UI',10));self.warn.pack(fill='x');self.warn.configure(state='disabled');self.status=ttk.Label(root,text='Готово к загрузке',padding=8);self.status.pack(fill='x');self.poll_id=root.after(100,self.poll)
    def changed(self,key):
        if self.mutating:return
        if self.link.get() and key=='count_x' and self.vars['count_y'].get()!=self.vars['count_x'].get():self.vars['count_y'].set(self.vars['count_x'].get())
        self.mark_dirty()
    def mark_dirty(self,*a):
        if self.mutating:return
        self.dirty=True;self.exportbtn.configure(state='disabled');self.status.configure(text='Настройки изменены — пересчитайте основу')
    def reset(self):
        self.mutating=True
        for k,l,d in FIELDS:self.vars[k].set(str(d))
        self.link.set(True);self.cut.set(True);self.diag.set('/');self.extra={};self.excluded=[];self.cutlist.selection_clear(0,'end')
        for v in self.palette_vars.values():v.set('Исходная техника')
        for v in self.large_vars.values():v.set(False)
        self.mutating=False;self.mark_dirty()
    def open(self):
        if self.busy:return
        p=filedialog.askopenfilename(filetypes=[('OXS','*.oxs *.xml'),('Все файлы','*')]);
        if p:self.open_path(p)
    def open_path(self,p):
        try:pat=core.parse(p)
        except Exception as e:messagebox.showerror('Не удалось открыть',str(e));return
        self.diag.set('/');self.source=Path(p);self.pattern=pat;self.result=None;self.lastkey=None;self.image=None;self.canvas.delete("all");self.extra={};self.excluded=[];self.filelabel.configure(text=self.source.name);self.cutlist.delete(0,'end');self.palette_vars={};self.large_vars={}
        for child in self.material.winfo_children():child.destroy()
        ttk.Label(self.material,text='Исходный бисер: направление (проверить по инструкции)').pack(anchor='w');combo=ttk.Combobox(self.material,textvariable=self.diag,values=['/','\\'],state='readonly',width=6);combo.pack(anchor='w');combo.bind('<<ComboboxSelected>>',self.mark_dirty)
        canvas=tk.Canvas(self.material,highlightthickness=0,width=300); scroll=ttk.Scrollbar(self.material,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set);frame=ttk.Frame(canvas);canvas.create_window((0,0),window=frame,anchor='nw');frame.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        bead_indices={o['pal'] for o in pat['objects'] if o['kind']=='bead'}
        for idx,item in sorted(pat['palette'].items()):
            if idx==0:continue
            row=ttk.Frame(frame,padding=4);row.pack(fill='x');tk.Label(row,bg='#'+item.get('color','888888'),width=3).pack(side='left');ttk.Label(row,text=item.get('number',str(idx)),wraplength=230).pack(side='left',padx=5);v=tk.StringVar(value='Исходная техника');self.palette_vars[idx]=v;c=ttk.Combobox(frame,textvariable=v,values=list(MODES),state='readonly',width=25);c.pack(anchor='w',padx=8);c.bind('<<ComboboxSelected>>',self.mark_dirty)
            if idx in bead_indices:
                b=tk.BooleanVar(value=False);self.large_vars[idx]=b;ttk.Checkbutton(frame,text='Крупное украшение: проколы вручную',variable=b,command=self.mark_dirty).pack(anchor='w',padx=8)
        ttk.Button(frame,text='Все цвета → бисер /',command=lambda:self.set_all('Бисер /')).pack(fill='x',pady=5);ttk.Button(frame,text='Все цвета → крест',command=lambda:self.set_all('Полный крест')).pack(fill='x');self.mark_dirty();self.calculate()
    def set_all(self,mode):
        for v in self.palette_vars.values():v.set(mode)
        self.mark_dirty()
    def config(self):
        c={**self.extra,**{k:float(v.get().replace(',','.')) for k,v in self.vars.items()}};c['count_y']=c['count_x'] if self.link.get() else c['count_y'];c.update(cutouts=self.cut.get(),bead_diagonal=self.diag.get(),exclude=self.excluded.copy(),techniques={str(k):MODES[v.get()] for k,v in self.palette_vars.items()},large_bead_palette=[k for k,v in self.large_vars.items() if v.get()]);
        if not all(math.isfinite(c[k]) for k,_,_ in FIELDS) or min(c[k] for k in ('count_x','count_y','diameter','thickness'))<=0 or min(c[k] for k in ('outer','inner','outer_smooth','inner_smooth','min_area','min_radius'))<0:raise ValueError('Проверьте числовые параметры')
        return c
    def save_config(self):
        if not self.pattern:return
        try:c=self.config()
        except Exception as e:messagebox.showerror('Настройки',str(e));return
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:Path(p).write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf8')
    def load_config(self):
        if not self.pattern or self.busy:return
        p=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
        if not p:return
        try:
            c=json.loads(Path(p).read_text(encoding='utf8')); c=c.get('settings',c);self.mutating=True; self.extra={k:v for k,v in c.items() if k in ('manual_points','density','profile','kerf','attachments','half_policy','knot_policy','fabric_mode','back_policy')};self.link.set(c.get('count_x',14)==c.get('count_y',14))
            for k,l,d in FIELDS:self.vars[k].set(str(c.get(k,d)))
            self.cut.set(c.get('cutouts',True));self.diag.set(c.get('bead_diagonal','/'));self.excluded=list(c.get('exclude',[])); inv={v:k for k,v in MODES.items()}
            for k,v in self.palette_vars.items():v.set(inv.get(c.get('techniques',{}).get(str(k),'original'),'Исходная техника'))
            for k,v in self.large_vars.items():v.set(k in c.get('large_bead_palette',[]))
        except Exception as e:messagebox.showerror('Настройки',str(e))
        finally:self.mutating=False
        self.lastkey=None;self.mark_dirty();self.calculate()
    def cut_changed(self,e=None):
        if self.mutating or self.busy:return
        self.excluded=[i+1 for i in self.cutlist.curselection()];self.mark_dirty()
    def calculate(self):
        if not self.pattern or self.busy:return
        try:c=self.config()
        except Exception as e:messagebox.showerror('Параметры',str(e));return
        # IDs only stable while geometry settings unchanged.
        key=tuple(c[k] for k in ('count_x','count_y','outer','inner','outer_smooth','inner_smooth','min_radius'))+(tuple(c['large_bead_palette']),)
        if getattr(self,'lastkey',None) is not None and self.lastkey!=key:c['exclude']=[];self.excluded=[]
        self.lastkey=key;pat=self.pattern;self.busy=True;self.dirty=False;self.updatebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.configure(text='Расчёт геометрии…')
        def work():
            try:
                r=core.build(pat,c);p=Path(self.temp.name)/'preview.png';core.render(r,p);self.events.put(('built',r,p))
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        try:
            while True:
                e=self.events.get_nowait();self.busy=False;self.updatebtn.configure(state='normal')
                if e[0]=='built':
                    self.result=e[1];self.image=Image.open(e[2]).copy();getattr(self,'preview_refresh',self.fit)();self.mutating=True;self.cutlist.delete(0,'end');
                    for i,(p,q) in enumerate(self.result['candidates'],1):
                        self.cutlist.insert('end',f'{i:02d} — {p.area:.2f} мм²');
                        if i in self.excluded:self.cutlist.selection_set(i-1)
                    self.mutating=False;m=self.result['metrics'];self.metrics.configure(text=f"{m['width_mm']:.1f} × {m['height_mm']:.1f} мм  |  {m['holes']} отверстий  |  {m['cutouts']} вырезов  |  {m['pla_g']:.2f} г  |  {m['cut_mm']/1000:.2f} м реза  |  частей: {m['components']}");self.warn.configure(state='normal');self.warn.delete('1.0','end');self.warn.insert('end',('Тканевая схема: предупреждения относятся к адаптации под пластик.\n' if self.result['settings'].get('fabric_mode') else '')+'\n'.join(translate_warning(w) for w in self.result['warnings']) or 'Расчётных предупреждений нет. Физическая прочность не проверена.');self.warn.configure(state='disabled');self.status.configure(text='Расчёт завершён' if not self.dirty else 'Настройки изменены — пересчитайте основу')
                elif e[0]=='exported':self.status.configure(text='Экспорт завершён: '+e[1]);messagebox.showinfo('Экспорт','Файлы сохранены в:\n'+e[1])
                else:self.dirty=True;self.status.configure(text='Ошибка');messagebox.showerror('Ошибка',e[1])
                if self.result and not self.dirty:self.exportbtn.configure(state='normal')
        except queue.Empty:pass
        self.poll_id=self.root.after(100,self.poll)
    def fit(self):
        if self.image:self.zoom=min(max(100,self.canvas.winfo_width()-10)/self.image.width,max(100,self.canvas.winfo_height()-10)/self.image.height);self.draw()
    def scale(self,f):
        if self.image:self.zoom=max(.08,min(5,self.zoom*f));self.draw()
    def draw(self):
        im=self.image.resize((max(1,int(self.image.width*self.zoom)),max(1,int(self.image.height*self.zoom))),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(im);self.canvas.delete('all');self.canvas.create_image(0,0,image=self.photo,anchor='nw');self.canvas.configure(scrollregion=(0,0,im.width,im.height))
    def export(self):
        if self.busy or self.dirty or not self.result:return
        r=self.result;m=r['metrics'];
        if m['holes_outside'] or m['components']!=1 or m['pending_ornaments'] or r['warnings']:
            if not messagebox.askyesno('Предупреждения','Есть предупреждения или неподтверждённые параметры. Экспортировать экспериментальные файлы?'):return
        p=filedialog.askdirectory();
        if not p:return
        target=Path(p)/(self.source.stem+'_base');target.mkdir(exist_ok=True);i=2
        while any(target.iterdir()):target=Path(p)/(self.source.stem+f'_base_{i}');target.mkdir(exist_ok=True);i+=1
        stl=self.stl.get();self.busy=True;self.updatebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.configure(text='Экспорт…')
        def work():
            try:core.export(r,target,stl);self.events.put(('exported',str(target)))
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
if __name__=='__main__':
    root=tk.Tk();Studio(root);root.mainloop()
