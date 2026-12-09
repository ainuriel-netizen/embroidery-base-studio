"""Interactive local editor, based on the v0.2 desktop interface."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path
import copy, json, math
import numpy as np
from shapely.geometry import Point
import core
from legacy_ui import Studio as PreviousStudio, FIELDS, MODES

class Studio(PreviousStudio):
    def __init__(self, root):
        super().__init__(root)
        root.title('Embroidery Base Studio 0.5.5 • визуализация')
        self.history=[]; self.future=[]; self.selected=None; self.loading=False; self.source_xml=None
        self.tool=tk.StringVar(value='Вырезы'); self.snap=tk.BooleanVar(value=True)
        self.layer=tk.StringVar(value='Основа + отверстия'); self.show_labels=tk.BooleanVar(value=True);self.show_risks=tk.BooleanVar(value=False)
        self.mm_scale=4.; self.origin=(0.,0.); self.move_start=None;self.fit_next=True;self.half_start=None;self.half_rect=None
        bar=ttk.Frame(root,padding=(12,4));bar.pack(fill='x',before=self.status)
        ttk.Button(bar,text='Открыть проект',command=self.open_project).pack(side='left')
        ttk.Button(bar,text='Сохранить проект',command=self.save_project).pack(side='left',padx=4)
        ttk.Button(bar,text='↶ Отменить',command=self.undo).pack(side='left')
        ttk.Button(bar,text='↷ Повторить',command=self.redo).pack(side='left')
        ttk.Button(bar,text='Сброс ручных правок',command=self.clear_edits).pack(side='left',padx=4)
        ttk.Button(bar,text='Визуализация…',command=self.visualization_dialog).pack(side='left',padx=4)
        tools=ttk.Frame(root,padding=(12,4));tools.pack(fill='x',before=self.status)
        ttk.Label(tools,text='Инструмент:').pack(side='left')
        ttk.Combobox(tools,textvariable=self.tool,state='readonly',values=['Вырезы','Добавить','Удалить','Переместить','Диаметр','Ушко','Бахрома','Убрать крепление','Полукрест: участок'],width=18).pack(side='left',padx=4)
        ttk.Checkbutton(tools,text='Привязка',variable=self.snap).pack(side='left')
        c=ttk.Combobox(tools,textvariable=self.layer,state='readonly',values=['Основа + отверстия','Контур','Вышивка','Исходная схема'],width=23);c.pack(side='left',padx=5);c.bind('<<ComboboxSelected>>',lambda e:self.draw())
        ttk.Checkbutton(tools,text='Номера вырезов',variable=self.show_labels,command=self.draw).pack(side='left')
        ttk.Checkbutton(tools,text='Слабые места',variable=self.show_risks,command=self.draw).pack(side='left')
        self.canvas.bind('<Button-1>',self.click); self.canvas.bind('<ButtonRelease-1>',self.release);self.canvas.bind('<B1-Motion>',self.half_drag)
        root.bind('<Control-z>',lambda e:self.undo());root.bind('<Control-y>',lambda e:self.redo())
        prodbar=ttk.Frame(root,padding=(12,2));prodbar.pack(fill='x',before=self.status)
        ttk.Button(tools,text='Полукресты…',command=self.half_dialog).pack(side='left',padx=4)
        ttk.Button(bar,text='Узелки…',command=self.knot_dialog).pack(side='left',padx=4)
        ttk.Button(prodbar,text='Бэкстич…',command=self.back_dialog).pack(side='left',padx=4)
        ttk.Button(prodbar,text='Производство…',command=self.production_dialog).pack(side='left',padx=4)
        ttk.Button(prodbar,text='Тестовый ZIP…',command=self.diagnostic_bundle).pack(side='left')
        ttk.Button(prodbar,text='Тестовые пластины…',command=self.calibration_export).pack(side='left',padx=4)
        ttk.Button(prodbar,text='Сохранить профиль…',command=self.save_production_profile).pack(side='left')
        ttk.Button(prodbar,text='Загрузить профиль…',command=self.load_production_profile).pack(side='left',padx=4)
        ttk.Label(prodbar,text='Каунт:').pack(side='left');self.count_preset=tk.StringVar(value='14')
        self.preset_box=ttk.Combobox(prodbar,textvariable=self.count_preset,values=['12','12.5','14','16','18','Custom'],width=7,state='readonly');self.preset_box.pack(side='left');self.preset_box.bind('<<ComboboxSelected>>',self.apply_count_preset)
        self.vars['count_x'].trace_add('write',lambda *a:self.sync_count_preset())
        self.tool.trace_add('write',lambda *a:self.help_tool())
    def apply_half_policy(self, hp):
        if self.busy or not self.pattern:return False
        try:core.validate_half_policy(self.pattern,hp)
        except ValueError as e:messagebox.showerror('Полукресты',str(e));return False
        if self.extra.get('half_policy',{})==hp:return True
        if self.extra.get('hole_edits'):
            messagebox.showwarning('Полукресты','Сохраните проект и сбросьте ручные правки отверстий перед изменением направления.');return False
        self.record();self.extra['half_policy']=copy.deepcopy(hp);self.mark_dirty();self.calculate();return True
    def half_dialog(self):
        if not self.pattern or self.busy or self.dirty:return
        hp=copy.deepcopy(self.extra.get('half_policy',{}));win=tk.Toplevel(self.root);win.title('Направление полукрестов');win.transient(self.root);win.grab_set()
        labels={'Авторское / текущее':'original','/':'/',chr(92):chr(92)};inv={v:k for k,v in labels.items()}
        glob=tk.StringVar(value=inv[hp.get('global','original')]);uni=tk.BooleanVar(value=hp.get('universal',False))
        ttk.Label(win,text='Общее направление (для всех стежков, адаптированных в полукрест)').pack(anchor='w',padx=10,pady=5)
        ttk.Combobox(win,textvariable=glob,values=list(labels),state='readonly').pack(fill='x',padx=10)
        ttk.Checkbutton(win,text='Универсальная перфорация: четыре угла вместо двух',variable=uni).pack(anchor='w',padx=10,pady=6)
        ttk.Label(win,text='По цветам: наследовать общую настройку или задать направление.').pack(anchor='w',padx=10)
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True,padx=10);cv=tk.Canvas(frame,height=220,width=440);scroll=ttk.Scrollbar(frame,orient='vertical',command=cv.yview);scroll.pack(side='right',fill='y');cv.pack(side='left',fill='both',expand=True);cv.configure(yscrollcommand=scroll.set);rows=ttk.Frame(cv);cv.create_window(0,0,window=rows,anchor='nw');rows.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')))
        variables={};inherit='Наследовать'
        for pal in sorted({o['pal'] for o in self.result['adapted'] if o.get('mode','').startswith('half')}):
            item=self.pattern['palette'][pal];row=ttk.Frame(rows);row.pack(fill='x',pady=2);tk.Label(row,bg='#'+item.get('color','888888'),width=3).pack(side='left');ttk.Label(row,text=f"{pal}: {item.get('number','')}",width=20).pack(side='left');v=tk.StringVar(value=inv.get(hp.get('palette',{}).get(str(pal)),inherit));variables[str(pal)]=v;ttk.Combobox(row,textvariable=v,values=[inherit,*labels],state='readonly',width=22).pack(side='left')
        clear=tk.BooleanVar(value=False);ttk.Checkbutton(win,text=f"Сбросить настройки участков ({len(hp.get('region',{}))} стежков)",variable=clear).pack(anchor='w',padx=10)
        def apply():
            palette=dict(hp.get('palette',{}))
            for k,v in variables.items():
                if v.get()==inherit:palette.pop(k,None)
                else:palette[k]=labels[v.get()]
            hp.update({'global':labels[glob.get()],'palette':palette,'universal':uni.get()})
            if clear.get():hp.pop('region',None);hp.pop('source',None)
            if self.apply_half_policy(hp):win.destroy()
        ttk.Button(win,text='Применить',command=apply).pack(pady=8);ttk.Button(win,text='Выделить участок',command=lambda:(win.destroy(),self.layer.set('Вышивка'),self.tool.set('Полукрест: участок'),self.draw())).pack(pady=(0,8))
    def half_drag(self,e):
        if self.half_start is None:return
        self.canvas.delete('half_selection');a,b=self.screen(*self.half_start);d,f=self.screen(*self.world(e));self.half_rect=self.canvas.create_rectangle(a,b,d,f,outline='#2469a0',dash=(4,3),width=2,tags=('half_selection',))
    def half_indices(self,start,end):
        c=self.result['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y'];x0,x1=sorted((start[0],end[0]));y0,y1=sorted((start[1],end[1]))
        if abs(x1-x0)<.2*sx and abs(y1-y0)<.2*sy:
            x0=math.floor(start[0]/sx)*sx;x1=x0+sx;y0=math.floor(start[1]/sy)*sy;y1=y0+sy
        return [o['source_index'] for o in self.result['adapted'] if o.get('mode','').startswith('half') and x0<=(o['x']+.5)*sx<=x1 and y0<=(o['y']+.5)*sy<=y1]
    def apply_half_region(self,indices,value):
        hp=copy.deepcopy(self.extra.get('half_policy',{}));region=hp.setdefault('region',{})
        for i in indices:
            if value=='inherit':region.pop(str(i),None)
            else:region[str(i)]=value
        hp['source']=core.half_source(self.pattern)
        return self.apply_half_policy(hp)
    def half_region_dialog(self,start,end):
        indices=self.half_indices(start,end)
        if not indices:return
        win=tk.Toplevel(self.root);win.title('Направление участка');win.transient(self.root);win.grab_set()
        ttk.Label(win,text=f'Выбрано полукрестов: {len(indices)}').pack(padx=12,pady=8)
        for label,value in [('Диагональ /','/'),('Диагональ '+chr(92),chr(92)),('Авторское / текущее','original'),('Наследовать цвет / общую настройку','inherit')]:
            def apply(v=value):
                if self.apply_half_region(indices,v):win.destroy()
            ttk.Button(win,text=label,command=apply).pack(fill='x',padx=12,pady=3)
        ttk.Button(win,text='Отмена',command=win.destroy).pack(pady=8)
    def apply_knot_policy(self, edits, fabric=False):
        if self.busy or self.dirty or not self.result:return False
        kp={'source':core.half_source(self.pattern),'edits':edits} if edits else {}
        try:core.build(self.pattern,{**self.config(),'knot_policy':kp,'fabric_mode':fabric})
        except Exception as e:messagebox.showwarning('Узелки',str(e));return False
        self.record();self.extra.update(knot_policy=kp,fabric_mode=fabric);self.mark_dirty();self.calculate();return True
    def knot_dialog(self):
        if self.busy or self.dirty or not self.result:return
        from knot_adaptation import proposals, allocate, target_key
        win=tk.Toplevel(self.root);win.title('Адаптация узелков');win.geometry('760x680');win.transient(self.root);win.grab_set()
        r=self.result;c=r['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y']; edits=copy.deepcopy(c['knot_policy'].get('edits',{}));fabric=tk.BooleanVar(value=c['fabric_mode']);limit=tk.StringVar(value=str(min(sx,sy)/2))
        if edits:
            try:r=core.build(self.pattern,{**c,'knot_policy':{}})
            except Exception as e:win.destroy();messagebox.showerror('Узелки',str(e));return
        ttk.Checkbutton(win,text='Тканевая схема (предупреждения о проколах остаются при экспорте)',variable=fabric).pack(anchor='w',padx=8)
        bar=ttk.Frame(win);bar.pack(fill='x');ttk.Label(bar,text='Макс. смещение, мм').pack(side='left');ttk.Entry(bar,textvariable=limit,width=9).pack(side='left')
        lb=tk.Listbox(win,exportselection=False);lb.pack(fill='both',expand=True,padx=8,pady=4)
        choice=ttk.Combobox(win,state='readonly');choice.pack(fill='x',padx=8);detail=ttk.Label(win,text='');detail.pack(fill='x',padx=8)
        preview=tk.Canvas(win,height=110,bg='#f4eee1');preview.pack(fill='x',padx=8)
        ttk.Label(win,text='Белый — обычный прокол; жёлтый — дробный; красный — занятый узелком.').pack(anchor='w',padx=8)
        rows=[];opts=[]
        def refresh():
            nonlocal rows
            try:rows=proposals(r,float(limit.get().replace(',','.')))
            except ValueError as e:messagebox.showwarning('Узелки',str(e),parent=win);return
            rows += [dict(index=o['source_index'],original=o['original_at'],candidates=[]) for o in r['knots'] if 'original_at' in o]
            lb.delete(0,'end')
            for q in rows:
                k=str(q['index']);reserved={target_key(v['at']) for j,v in edits.items() if j!=k};n=sum(target_key(v['at']) not in reserved for v in q['candidates']);lb.insert('end',f"#{k} • {q['original']} • {n} свободных вариантов"+(f" • выбрано → {edits[k]['at']}" if k in edits else ''))
            if rows:lb.selection_set(0);select()
            else:choice.set('Нет неразрешённых узелков');detail.configure(text='Все узелки имеют прокол.');preview.delete('all')
        def select(e=None):
            nonlocal opts
            if not lb.curselection():return
            q=rows[lb.curselection()[0]];reserved={target_key(v['at']) for k,v in edits.items() if k!=str(q['index'])};opts=[v for v in q['candidates'] if target_key(v['at']) not in reserved];choice['values']=[f"{'Новый прокол' if v['action']=='add' else 'Существующий'}: {v['at']} • {v['distance_mm']:.3f} мм" for v in opts];choice.current(0) if opts else choice.set('Нет безопасного предложения');detail.configure(text=f"Авторская позиция: {q['original']} • {'заняты другими узелками' if q['candidates'] and not opts else 'нет безопасного прокола в радиусе' if not opts else 'выберите прокол'}");draw_candidate()
        def draw_candidate(e=None):
            preview.delete('all')
            if not lb.curselection():return
            q=rows[lb.curselection()[0]]; ox,oy=q['original'];scale=35;cx,cy=180,55
            for (x,y),rr in zip(r['xy'],r['radii']):
                a,b=(x/sx-ox)*scale+cx,(y/sy-oy)*scale+cy
                if 0<a<360 and 0<b<110:
                    from backstitch_adaptation import grid
                    pos=target_key((x/sx,y/sy));occupied=pos in {target_key(v['at']) for v in edits.values()} or pos in {target_key((o['x'],o['y'])) for o in r['knots'] if o['status']=='shared'}
                    preview.create_oval(a-rr/sx*scale,b-rr/sy*scale,a+rr/sx*scale,b+rr/sy*scale,fill='#e0a39b' if occupied else '#f6d49a' if not grid(pos) else 'white',outline='#888')
            preview.create_oval(cx-5,cy-5,cx+5,cy+5,fill='#bd713b');i=choice.current()
            if i>=0:
                x,y=opts[i]['at'];a,b=(x-ox)*scale+cx,(y-oy)*scale+cy
                preview.create_line(cx,cy,a,b,fill='#275a9b',arrow='last',width=2);preview.create_oval(a-6,b-6,a+6,b+6,outline='#275a9b',width=2)
        choice.bind('<<ComboboxSelected>>',draw_candidate)
        def choose_mouse(e):
            if not lb.curselection() or not opts:return
            ox,oy=rows[lb.curselection()[0]]['original']; d=[math.hypot(e.x-(180+(v['at'][0]-ox)*35),e.y-(55+(v['at'][1]-oy)*35)) for v in opts];i=min(range(len(d)),key=d.__getitem__)
            if d[i]<=14:choice.current(i);draw_candidate()
        preview.bind('<Button-1>',choose_mouse)
        def stage():
            if lb.curselection() and choice.current()>=0:
                edits[str(rows[lb.curselection()[0]]['index'])]=copy.deepcopy(opts[choice.current()]);refresh()
        def reject():
            if lb.curselection():edits.pop(str(rows[lb.curselection()[0]]['index']),None);refresh()
        def batch():
            edits.update(allocate(rows,edits));refresh()
        def manual():
            if not lb.curselection():return
            q=rows[lb.curselection()[0]];a=simpledialog.askstring('Координаты','X, Y в клетках (через пробел)',parent=win)
            if a is None:return
            try:
                x,y=map(float,a.replace(',','.').split());at=[x,y]
                if not all(math.isfinite(v) for v in at) or target_key(at) in {target_key(v['at']) for k,v in edits.items() if k!=str(q['index'])} or target_key(at) in {target_key((o['x'],o['y'])) for o in r['knots'] if o['status']=='shared' and o['source_index']!=q['index']}:raise ValueError('Прокол занят или координаты некорректны')
                dest=np.array([x*sx,y*sy]);action='reuse' if any(np.linalg.norm(p-dest)<1e-6 for p in r['xy']) else 'add';edits[str(q['index'])]={'at':at,'action':action};refresh()
            except ValueError as e:messagebox.showwarning('Узелки',str(e),parent=win)
        def apply():
            if self.apply_knot_policy(edits,fabric.get()):win.destroy()
        ttk.Button(bar,text='Найти',command=refresh).pack(side='left');lb.bind('<<ListboxSelect>>',select)
        for label,fn in [('Принять вариант',stage),('Оставить как есть',reject),('Принять свободные существующие проколы',batch),('Свои координаты…',manual),('Сбросить все перемещения',lambda:(edits.clear(),refresh())),('Применить и пересчитать',apply),('Отмена',win.destroy)]:ttk.Button(win,text=label,command=fn).pack(fill='x',padx=8,pady=1)
        refresh()
    def export(self):
        if self.result and not self.dirty and not self.busy and self.result.get('fractional_lines',0):
            if not messagebox.askyesno('Дробный бэкстич',f"Осталось дробных отрезков: {self.result['fractional_lines']}. Это не готовая основа для пластика. Экспортировать только для диагностики?"):return
        super().export()
    def apply_back_policy(self, edits):
        if self.busy or self.dirty or not self.result:return False
        if self.excluded or self.extra.get('include') or self.extra.get('hole_edits'):
            messagebox.showwarning('Бэкстич','Сначала сохраните проект и сбросьте ручные вырезы/проколы: их координаты могут измениться.');return False
        bp={'source':core.half_source(self.pattern),'edits':edits} if edits else {}
        try:core.build(self.pattern,{**self.config(),'back_policy':bp})
        except Exception as e:messagebox.showwarning('Бэкстич',str(e));return False
        self.record();self.extra['back_policy']=bp;self.mark_dirty();self.calculate();return True
    def back_dialog(self):
        if self.busy or self.dirty or not self.result:return
        from backstitch_adaptation import plan,key,endpoints,grid,adapted_lines,classify
        r=self.result;c=r['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y']
        edits,unresolved=plan(self.pattern,c,[(x/sx,y/sy) for x,y in r['xy']]);selected=set(edits);types=classify(self.pattern,edits);labels={"merge":"Объединение","straight":"Без смены наклона","adjust":"Изменение наклона"}
        win=tk.Toplevel(self.root);win.title('Адаптация бэкстича');win.geometry('820x620');win.transient(self.root);win.grab_set()
        ttk.Label(win,text='Целая сетка • общие вершины перемещаются вместе • исходный OXS сохраняется').pack(pady=5)
        ttk.Label(win,text=f'Объединения: {sum(v is None for v in edits.values())}; переносы: {sum(v is not None for v in edits.values())}; без решения: {len(unresolved)}.').pack(pady=3)
        items=sorted(edits,key=lambda k: (('merge','straight','adjust').index(types[k]),tuple(map(float,k.split(',')))))
        panel=ttk.Frame(win);panel.pack(fill='both',expand=True,padx=8);lb=tk.Listbox(panel,selectmode='multiple',exportselection=False,height=12);scroll=ttk.Scrollbar(panel,command=lb.yview);lb.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');lb.pack(side='left',fill='both',expand=True)
        for k in items:lb.insert('end',f'{labels[types[k]]}: {k} → {edits[k]}' if edits[k] is not None else f'{labels[types[k]]}: {k}')
        ttk.Label(win,text='Категории рассчитаны для полного набора предложений.').pack()
        lb.selection_set(0,'end')
        cv=tk.Canvas(win,bg='#f4eee1',height=230);cv.pack(fill='x',padx=8,pady=5)
        ttk.Label(win,text='Серый пунктир — исходный бэкстич; синий — после выбранных перемещений.').pack()
        def chosen():return {items[i]:edits[items[i]] for i in lb.curselection()}
        def draw(e=None):
            cv.delete('all');sel=lb.curselection();i=sel[-1] if sel else 0
            if not items:return
            ox,oy=map(float,items[i].split(','));scale=28;cx,cy=max(cv.winfo_width(),400)/2,115;cur=chosen()
            def screen(p):return ((p[0]-ox)*scale+cx,(p[1]-oy)*scale+cy)
            for x in range(math.floor(ox)-12,math.floor(ox)+13):
                for y in range(math.floor(oy)-5,math.floor(oy)+6):
                    a,b=screen((x,y));cv.create_oval(a-2,b-2,a+2,b+2,fill='#a9a9a9',outline='')
            for hx,hy in r['xy']:
                p=(hx/sx,hy/sy)
                if abs(p[0]-ox)>12 or abs(p[1]-oy)>5:continue
                a,b=screen(p);cv.create_oval(a-4,b-4,a+4,b+4,fill='white' if grid(p) else '#edc58c',outline='#9c917e')
            for o in self.pattern['objects']:
                if o['kind']!='line':continue
                a,b=endpoints(o)
                if min(a[0],b[0])>ox+12 or max(a[0],b[0])<ox-12 or min(a[1],b[1])>oy+5 or max(a[1],b[1])<oy-5:continue
                cv.create_line(*screen(a),*screen(b),fill='#8e8e8e',dash=(3,3),width=3)
            for o in adapted_lines(self.pattern,cur):
                a,b=endpoints(o)
                if min(a[0],b[0])>ox+12 or max(a[0],b[0])<ox-12 or min(a[1],b[1])>oy+5 or max(a[1],b[1])<oy-5:continue
                cv.create_line(*screen(a),*screen(b),fill='#285b9e',width=1)
            cv.create_oval(cx-5,cy-5,cx+5,cy+5,outline='#b05232',width=2)
        lb.bind('<<ListboxSelect>>',draw);cv.bind('<Configure>',draw)
        def apply():
            if self.apply_back_policy(chosen()):win.destroy()
        bar=ttk.Frame(win);bar.pack(fill='x',pady=5)
        ttk.Button(bar,text='Выбрать все',command=lambda:(lb.selection_set(0,'end'),draw())).pack(side='left')
        ttk.Button(bar,text='Снять выбор',command=lambda:(lb.selection_clear(0,'end'),draw())).pack(side='left')
        ttk.Button(bar,text='Применить выбранные',command=apply).pack(side='left')
        ttk.Button(bar,text='Вернуть исходный бэкстич',command=lambda:win.destroy() if self.apply_back_policy({}) else None).pack(side='left')
        ttk.Button(bar,text='Отмена',command=win.destroy).pack(side='right')
        draw()
    def visualization_dialog(self):
        if self.busy or self.dirty or not self.result:
            messagebox.showinfo('Визуализация','Откройте схему и пересчитайте основу.');return
        from visualization_ui import VisualWindow
        VisualWindow(self.root,self.result)
    def sync_count_preset(self):
        try:v=float(self.vars['count_x'].get().replace(',','.'));label=f'{v:g}'
        except ValueError:label='Custom'
        self.count_preset.set(label if label in ('12','12.5','14','16','18') else 'Custom')
    def apply_count_preset(self,e=None):
        if not self.busy and self.count_preset.get()!='Custom':self.vars['count_x'].set(self.count_preset.get())
        elif self.busy:self.sync_count_preset()
    def calibration_export(self):
        if self.busy:return
        import threading, tempfile, shutil, calibration
        parent=filedialog.askdirectory(title='Папка для технологических пластин')
        if not parent:return
        out=Path(tempfile.mkdtemp(prefix='EBS_Calibration_',dir=parent))
        self.busy=True;self.updatebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.configure(text='Генерация технологических пластин…')
        def work():
            try:
                calibration.generate(out);here=Path(__file__).resolve().parent
                shutil.copyfile(here/'CALIBRATION_README.md',out/'README_RU.md');shutil.copyfile(here/'CALIBRATION_feedback.csv',out/'feedback.csv');shutil.copyfile(here/'calibration.py',out/'generate_plates.py');shutil.copyfile(here/'requirements.txt',out/'requirements.txt');self.events.put(('exported',str(out)))
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def save_production_profile(self):
        if self.busy:return
        if not self.pattern:messagebox.showinfo('Профиль','Сначала откройте схему.');return
        import production
        try:c={**core.DEFAULT,**self.config()}
        except Exception as e:messagebox.showerror('Профиль',str(e));return
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:
            try:production.save_profile(p,c)
            except Exception as e:messagebox.showerror('Профиль',str(e))
    def load_production_profile(self):
        if self.busy:return
        if not self.pattern:messagebox.showinfo('Профиль','Сначала откройте схему.');return
        import production
        p=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
        if not p:return
        try:
            c=production.load_profile(p)
            if self.pattern:core.build(self.pattern,{**self.config(),**c})
            self.mutating=True
            for k in ('diameter','thickness'):self.vars[k].set(str(c[k]))
            self.extra.update({k:c[k] for k in ('profile','kerf','density')})
        except Exception as e:messagebox.showerror('Профиль',str(e));return
        finally:self.mutating=False
        self.mark_dirty();self.calculate()
    def apply_attachments(self,ats):
        try:core.build(self.pattern,{**self.config(),'attachments':ats})
        except Exception as e:messagebox.showwarning('Крепление',str(e));return False
        self.record();self.extra['attachments']=copy.deepcopy(ats);self.mark_dirty();self.calculate();return True
    def edit_attachment(self,xy,mode):
        ats=copy.deepcopy(self.result['settings']['attachments']);c=self.result['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y']
        if mode=='Убрать крепление':
            candidates=[(math.hypot(xy[0]-a['at'][0]*sx,xy[1]-a['at'][1]*sy),i) for i,a in enumerate(ats) if math.hypot(xy[0]-a['at'][0]*sx,xy[1]-a['at'][1]*sy)<=max(a['outer_diameter']/2,5/self.mm_scale)]
            if candidates:ats.pop(min(candidates)[1]);self.apply_attachments(ats)
            return
        od=simpledialog.askfloat('Крепление','Внешний диаметр, мм:',initialvalue=5 if mode=='Ушко' else 3,minvalue=.2,maxvalue=30,parent=self.root)
        if od is None:return
        hd=simpledialog.askfloat('Крепление','Диаметр отверстия, мм:',initialvalue=min(od*.5,2 if mode=='Ушко' else 1),minvalue=.1,maxvalue=od,parent=self.root)
        if hd is None:return
        if hd>=od:messagebox.showwarning('Крепление','Отверстие должно быть меньше внешнего диаметра.');return
        at=self.grid(xy,self.snap.get());ats.append(dict(at=at,outer_diameter=od,hole_diameter=hd));self.apply_attachments(ats)
    def production_dialog(self):
        if self.busy or not self.pattern:return
        win=tk.Toplevel(self.root);win.title('Производственные параметры');win.transient(self.root);win.grab_set()
        profile=tk.StringVar(value=self.extra.get('profile','FDM'));kerf=tk.StringVar(value=str(self.extra.get('kerf',0)))
        ttk.Label(win,text='Профиль производства').pack(padx=12,pady=5);ttk.Combobox(win,textvariable=profile,values=['FDM','LASER'],state='readonly').pack()
        ttk.Label(win,text='Ширина лазерного реза (мм; 0 = без компенсации)').pack(padx=12,pady=5);ttk.Entry(win,textvariable=kerf).pack()
        ttk.Label(win,text='Крепления: X, Y в клетках схемы; внешний и внутренний диаметры в мм.\nКаждая строка — отдельное ушко или точка бахромы.\nКруг должен пересекать основу; отверстие проходит через обе детали.').pack(padx=12,pady=8)
        txt=tk.Text(win,width=55,height=8);txt.pack(padx=12);txt.insert('1.0','\n'.join(' '.join(map(str,[*a['at'],a['outer_diameter'],a['hole_diameter']])) for a in self.extra.get('attachments',[])))
        def apply():
            try:
                k=float(kerf.get().replace(',','.'));assert math.isfinite(k) and k>=0
                ats=[]
                for line in txt.get('1.0','end').splitlines():
                    if not line.strip():continue
                    x,y,d,h=map(float,line.replace(',','.').split());assert all(math.isfinite(v) for v in (x,y,d,h)) and 0<h<d
                    ats.append(dict(at=[x,y],outer_diameter=d,hole_diameter=h))
                core.build(self.pattern,{**self.config(),'profile':profile.get(),'kerf':k,'attachments':ats})
            except Exception as e:messagebox.showerror('Параметры',str(e) or 'Проверьте значения',parent=win);return
            self.record();self.extra.update(profile=profile.get(),kerf=k,attachments=ats);win.destroy();self.mark_dirty();self.calculate()
        ttk.Button(win,text='Применить',command=apply).pack(pady=12)
    def diagnostic_bundle(self):
        if self.busy or self.dirty or not self.result:return
        if not messagebox.askyesno('Тестовый пакет','ZIP включает исходную авторскую схему и настройки. Передавайте только для личного тестирования. Продолжить?'):return
        p=filedialog.asksaveasfilename(defaultextension='.zip',filetypes=[('ZIP','*.zip')]);
        if not p:return
        import threading, production
        r=self.result;xml=self.source_xml;name=self.source.name;stl=self.stl.get();self.busy=True;self.updatebtn.configure(state='disabled');self.exportbtn.configure(state='disabled');self.status.configure(text='Создание тестового пакета…')
        def work():
            try:production.bundle(r,xml,name,p,stl);self.events.put(('exported',str(p)))
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def help_tool(self):
        self.status.configure(text={'Вырезы':'Щёлкните по пронумерованной пустоте, чтобы переключить вырез.','Добавить':'Щёлкните по основе для нового отверстия.','Удалить':'Щёлкните по отверстию.','Переместить':'Нажмите на отверстие и отпустите в новой точке.','Диаметр':'Щёлкните по отверстию для изменения диаметра.','Ушко':'Щёлкните у края основы, затем задайте диаметры ушка.','Бахрома':'Щёлкните по месту крепления бахромы у края.','Убрать крепление':'Щёлкните по ушку или точке бахромы для удаления.','Полукрест: участок':'Выберите слой Вышивка и выделите прямоугольник мышью.'}[self.tool.get()])
    def open_path(self,p):
        self.history=[];self.future=[];self.selected=None;self.fit_next=True;self.half_start=None;self.half_rect=None;self.source_xml=Path(p).read_text(encoding='utf-8-sig');super().open_path(p)
    def config(self):
        c=super().config();c.setdefault('hole_edits',{});c.setdefault('include',[]);return c
    def calculate(self):
        if self.loading or self.busy or not self.pattern:return
        try:c=self.config()
        except Exception as e:messagebox.showerror('Параметры',str(e));return
        key=tuple(c[k] for k in ('count_x','count_y','outer','inner','outer_smooth','inner_smooth','min_radius'))+(tuple(c['large_bead_palette']),)
        # Cut IDs are valid only for unchanged candidate geometry. Never silently discard.
        if getattr(self,'lastkey',None) is not None and key!=self.lastkey and (self.excluded or self.extra.get('include')):
            messagebox.showwarning('Ручные вырезы','Изменились параметры контура. Верните прежние значения либо сбросьте ручные правки перед пересчётом: номера вырезов могут измениться.');return
        if getattr(self,'lastkey',None) is not None and key!=self.lastkey:
            self.history.clear();self.future.clear()
        super().calculate()
    def snapshot(self):return copy.deepcopy((self.excluded,self.extra.get('include',[]),self.extra.get('hole_edits',{}),self.cut.get(),self.extra.get('attachments',[]),self.extra.get('profile','FDM'),self.extra.get('kerf',0.),self.extra.get('half_policy',{}),self.extra.get('knot_policy',{}),self.extra.get('fabric_mode',False),self.extra.get('back_policy',{})))
    def restore(self,state):
        self.excluded,inc,ed,cut,ats,profile,kerf,hp,kp,fabric,bp=copy.deepcopy(state);self.cut.set(cut);self.extra.update(include=inc,hole_edits=ed,attachments=ats,profile=profile,kerf=kerf,half_policy=hp,knot_policy=kp,fabric_mode=fabric,back_policy=bp);self.mark_dirty();self.calculate()
    def record(self):self.history.append(self.snapshot());self.future.clear()
    def undo(self):
        if not self.busy and self.history:self.future.append(self.snapshot());self.restore(self.history.pop())
    def redo(self):
        if not self.busy and self.future:self.history.append(self.snapshot());self.restore(self.future.pop())
    def clear_edits(self):
        if self.busy or not self.pattern:return
        self.record();self.excluded=[];self.extra['include']=[];self.extra['hole_edits']={};self.extra['attachments']=[];self.extra['knot_policy']={};self.extra['back_policy']={};self.mark_dirty();self.calculate()
    def reset(self):
        if self.busy:return
        if self.pattern and (self.excluded or self.extra.get('hole_edits') or self.extra.get('include') or self.extra.get('attachments') or self.extra.get('half_policy') or self.extra.get('knot_policy') or self.extra.get('back_policy')):
            if not messagebox.askyesno('Сброс','Удалить ручные изменения и вернуть стандартные настройки?'):return
        self.history.clear();self.future.clear();super().reset();self.lastkey=None
    def cut_changed(self,e=None):
        if self.mutating or self.busy:return
        new=[i+1 for i in self.cutlist.curselection()]
        if new==self.excluded:return
        self.record();self.excluded=new;self.mark_dirty();self.calculate()
    def preview_refresh(self):
        if self.fit_next:self.fit_next=False;self.fit()
        else:self.draw()
    def fit(self):
        if self.result:
            x0,y0,x1,y1=self.result['base'].bounds;self.mm_scale=min(max(100,self.canvas.winfo_width()-30)/(x1-x0+10),max(100,self.canvas.winfo_height()-30)/(y1-y0+10));self.draw()
    def scale(self,f):
        if self.result:self.mm_scale=max(.3,min(60,self.mm_scale*f));self.draw()
    def screen(self,x,y):return ((x-self.origin[0])*self.mm_scale+12,(y-self.origin[1])*self.mm_scale+12)
    def world(self,e):return ((self.canvas.canvasx(e.x)-12)/self.mm_scale+self.origin[0],(self.canvas.canvasy(e.y)-12)/self.mm_scale+self.origin[1])
    def draw(self):
        if not self.result:return
        r=self.result;g=r['base'];c=r['settings'];x0,y0,x1,y1=g.bounds;self.origin=(x0-5,y0-5);cv=self.canvas;cv.delete('all');s=self.mm_scale;bg='#f0f2f0';mode=self.layer.get()
        def polygon(ring,fill,outline=''):
            coords=[v for x,y in ring.coords for v in self.screen(x,y)];cv.create_polygon(*coords,fill=fill,outline=outline,width=1)
        if mode!='Исходная схема':
            for p in core.polys(g):
                polygon(p.exterior,'#b5c9bb','#47614f')
                for h in p.interiors:polygon(h,bg,'#47614f')
        if mode in ('Вышивка','Исходная схема'):
            sx,sy=25.4/c['count_x'],25.4/c['count_y']; objects=r['adapted'] if mode=='Вышивка' else r['pattern']['objects']
            for o in sorted(objects,key=lambda o:o['kind']=='knot'):
                x,y=o['x']*sx,o['y']*sy;col='#'+r['pattern']['palette'][o['pal']].get('color','888888');a,b=self.screen(x,y);d,e=self.screen(x+sx,y+sy)
                if o['kind']=='knot':
                    t=max(2,min(sx,sy)*s*.21);cv.create_oval(a-t,b-t,a+t,b+t,fill=col,outline='#a65b24' if o.get('status') not in (None,'shared') else '#555555',width=1,tags=('knot',))
                elif o['kind']=='line':cv.create_line(a,b,*self.screen(o['x2']*sx,o['y2']*sy),fill=col,width=max(1,s*.5))
                elif o.get('mode',o['kind']).startswith('bead'):cv.create_oval(a+sx*s*.1,b+sy*s*.15,d-sx*s*.1,e-sy*s*.15,fill=col,outline='#777777')
                elif o.get('mode',o['kind']).startswith('half'):
                    direction=o.get('mode','half'+o.get('direction','/'))[-1];cv.create_line(*( (a,e,d,b) if direction=='/' else (a,b,d,e)),fill=col,width=max(1,min(sx,sy)*s*.35),tags=('half',))
                else:cv.create_rectangle(a,b,d,e,fill=col,outline='')
        if mode=='Основа + отверстия':
            for (x,y),rr,inside in zip(r['xy'],r['radii'],r['hole_inside']):
                a,b=self.screen(x,y);t=rr*s;bad=not inside;cv.create_oval(a-t,b-t,a+t,b+t,fill='#d95b55' if bad else 'white',outline='')
        if self.show_risks.get() and mode in ('Основа + отверстия','Контур'):
            risks=r['risks']
            for q in risks['web']:
                i,j=q['i'],q['j'];a,b=self.screen(*r['xy'][i]);d,e=self.screen(*r['xy'][j]);cv.create_line(a,b,d,e,fill='#bd2c26' if q['gap_mm']<=0 else '#d88a20',width=2,tags=('web_risk',))
            for q in risks['edge']:
                i=q['index'];a,b=self.screen(*r['xy'][i]);t=r['radii'][i]*s+2;cv.create_oval(a-t,b-t,a+t,b+t,outline='#bd2c26' if q['outside'] else '#d88a20',width=2,tags=('edge_risk',))
        if self.show_labels.get() and mode in ('Основа + отверстия','Контур'):
            for i,(p,q) in enumerate(r['candidates'],1):
                a,b=self.screen(q.x,q.y);active=c['cutouts'] and (p.area>=c['min_area'] or i in c['include']) and i not in c['exclude'];cv.create_text(a,b,text=str(i),fill='#a13732' if active else '#235e9a',font=('Segoe UI',9,'bold'))
        cv.configure(scrollregion=(0,0,(x1-x0+10)*s+24,(y1-y0+10)*s+24))
    def grid(self,xy,snap=False):
        c=self.result['settings'];v=[xy[0]*c['count_x']/25.4,xy[1]*c['count_y']/25.4];return [round(t) if snap else round(t,6) for t in v]
    def key(self,xy):return ','.join(f'{t:.6f}' for t in self.grid(xy))
    def find_hole(self,xy):
        r=self.result
        if not len(r['xy']):return None
        ds=np.linalg.norm(r['xy']-xy,axis=1);i=int(np.argmin(ds));return i if ds[i]<=max(r['radii'][i],5/self.mm_scale) else None
    def edit_key(self,xy):
        target=self.grid(xy)
        for k,v in self.extra.get('hole_edits',{}).items():
            if v is not None and np.linalg.norm(np.array(v['at'])-target)<1e-5:return k
        return self.key(xy)
    def change_hole(self,k,edit):
        self.record();self.extra.setdefault('hole_edits',{})[k]=edit;self.mark_dirty();self.calculate()
    def click(self,e):
        if self.busy or self.dirty or not self.result:return
        if self.tool.get()=='Полукрест: участок':
            if self.layer.get()!='Вышивка':return
            self.half_start=self.world(e);return
        if self.layer.get() not in ('Основа + отверстия','Контур'):return
        xy=self.world(e);mode=self.tool.get();r=self.result;c=r['settings'];i=self.find_hole(xy)
        if mode in ('Ушко','Бахрома','Убрать крепление'):self.edit_attachment(xy,mode);return
        if mode=='Вырезы':
            hits=[j for j,(p,q) in enumerate(r['candidates'],1) if p.covers(Point(*xy)) or q.distance(Point(*xy))<5/self.mm_scale]
            if not hits:return
            j=hits[0];self.record();inc=self.extra.setdefault('include',[]);active=c['cutouts'] and (r['candidates'][j-1][0].area>=c['min_area'] or j in inc) and j not in self.excluded
            if active:self.excluded.append(j);inc[:]=[v for v in inc if v!=j]
            else:self.excluded=[v for v in self.excluded if v!=j];inc.append(j);self.cut.set(True)
            self.mark_dirty();self.calculate()
        elif mode=='Добавить':
            if i is not None:return
            at=self.grid(xy,self.snap.get());k=','.join(f'{t:.6f}' for t in at);dest=np.array([at[0]*25.4/c['count_x'],at[1]*25.4/c['count_y']]);
            if len(r['xy']) and np.min(np.linalg.norm(r['xy']-dest,axis=1))<1e-5:return
            if k in self.extra.get('hole_edits',{}) and self.extra['hole_edits'][k] is not None:messagebox.showwarning('Отверстие','Эта исходная точка уже перемещена.');return
            self.change_hole(k,{'at':at,'diameter':c['diameter']})
        elif i is not None:
            old=r['xy'][i]
            if any(np.linalg.norm(old-np.array(a))<1e-6 for a,rr in r.get('attachment_holes',[])):
                messagebox.showinfo('Крепление','Редактируйте крепление через Производство…');return
            k=self.edit_key(old);diam=float(r['radii'][i]*2)
            if mode=='Удалить':self.change_hole(k,None)
            elif mode=='Переместить':self.move_start=(k,diam,old.copy())
            elif mode=='Диаметр':
                val=simpledialog.askfloat('Диаметр','Диаметр отверстия, мм:',initialvalue=diam,minvalue=.1,maxvalue=20,parent=self.root)
                if val is not None:self.change_hole(k,{'at':self.grid(old),'diameter':val})
    def release(self,e):
        if self.half_start is not None:
            start=self.half_start;self.half_start=None;self.canvas.delete('half_selection');self.half_rect=None
            if not self.busy and not self.dirty:self.half_region_dialog(start,self.world(e))
            return
        if self.move_start is None:return
        k,diam,old=self.move_start;self.move_start=None
        if self.busy or self.dirty:return
        xy=self.world(e);at=self.grid(xy,self.snap.get());c=self.result['settings'];dest=np.array([at[0]*25.4/c['count_x'],at[1]*25.4/c['count_y']]);idx=self.find_hole(dest)
        if idx is not None and np.linalg.norm(self.result['xy'][idx]-old)>1e-5:messagebox.showwarning('Отверстие','В этой точке уже есть отверстие.');return
        self.change_hole(k,{'at':at,'diameter':diam})
    def load_config(self):
        if self.busy:return
        if self.pattern and (self.excluded or self.extra.get('include') or self.extra.get('hole_edits') or self.extra.get('attachments') or self.extra.get('half_policy') or self.extra.get('knot_policy') or self.extra.get('back_policy')):
            messagebox.showwarning('Настройки','Сначала сохраните проект и сбросьте ручные правки.');return
        self.history.clear();self.future.clear();super().load_config()
    def mark_dirty(self,*a):
        super().mark_dirty(*a)
    def save_project(self):
        if not self.pattern or self.busy:return
        if self.dirty:messagebox.showwarning('Проект','Сначала пересчитайте основу.');return
        try:c=self.config()
        except Exception as e:messagebox.showerror('Проект',str(e));return
        p=filedialog.asksaveasfilename(defaultextension='.ebs',filetypes=[('Embroidery Base Studio','*.ebs')]);
        if p:Path(p).write_text(json.dumps({'format':'EBS-project','version':core.VERSION,'source_name':self.source.name,'oxs':self.source_xml,'settings':c},ensure_ascii=False,indent=2),encoding='utf8')
    def open_project(self):
        if self.busy:return
        p=filedialog.askopenfilename(filetypes=[('Embroidery Base Studio','*.ebs')]);
        if not p:return
        try:
            data=json.loads(Path(p).read_text(encoding='utf8'));assert data['format']=='EBS-project';c=data['settings'];src=Path(self.temp.name)/Path(data['source_name']).name;src.write_text(data['oxs'],encoding='utf8');core.parse(src)
            self.loading=True;self.open_path(src);self.mutating=True;self.extra={k:copy.deepcopy(c[k]) for k in ('manual_points','density','hole_edits','include','profile','kerf','attachments','half_policy','knot_policy','fabric_mode','back_policy') if k in c};self.excluded=list(c.get('exclude',[]));self.link.set(c.get('count_x',14)==c.get('count_y',14))
            for k,l,d in FIELDS:self.vars[k].set(str(c.get(k,d)))
            self.cut.set(c.get('cutouts',True));self.diag.set(c.get('bead_diagonal','/'));inv={v:k for k,v in MODES.items()}
            for k,v in self.palette_vars.items():v.set(inv.get(c.get('techniques',{}).get(str(k),'original'),'Исходная техника'))
            for k,v in self.large_vars.items():v.set(k in c.get('large_bead_palette',[]))
        except Exception as e:messagebox.showerror('Проект',str(e));return
        finally:self.loading=False;self.mutating=False
        self.lastkey=None;self.mark_dirty();self.calculate()

if __name__=='__main__':
    root=tk.Tk();Studio(root);root.mainloop()
