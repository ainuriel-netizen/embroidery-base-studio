"""Independent preview window. Snapshot of the last computed geometry."""
import tkinter as tk
from tkinter import ttk, filedialog, colorchooser, messagebox
from PIL import Image, ImageTk
import threading, queue
import visualization as vis

class VisualWindow:
    def __init__(self,root,result):
        self.result=result;self.win=tk.Toplevel(root);self.win.title('Визуализация вышивки • 0.5.4');self.win.geometry('1000x740');self.win.minsize(700,460)
        self.q=queue.Queue();self.working=False;self.closed=False;self.image=None;self.photo=None
        self.vars={k:tk.StringVar(value=str(v)) for k,v in vis.DEFAULTS.items()}
        self.vars['background'].set('#e9e9e9');self.zoom=tk.StringVar(value='Вписать');self.win.protocol('WM_DELETE_WINDOW',self.close)
        pane=ttk.Frame(self.win,padding=8);pane.pack(fill='x')
        ttk.Label(pane,text='Цвет основы').grid(row=0,column=0,sticky='w');ttk.Entry(pane,textvariable=self.vars['base_color'],width=10).grid(row=1,column=0,sticky='w');ttk.Button(pane,text='…',width=3,command=self.choose_color).grid(row=1,column=1)
        for i,(key,label) in enumerate([('bead_diameter','Бисер Ø, мм'),('bead_length','Длина, мм'),('thread_width','Толщина нити*'),('pixels_per_mm','Пикс/мм')],2):
            ttk.Label(pane,text=label).grid(row=0,column=i,padx=5,sticky='w');ttk.Entry(pane,textvariable=self.vars[key],width=10).grid(row=1,column=i,padx=5)
        ttk.Label(pane,text='Верхний стежок').grid(row=0,column=6);ttk.Combobox(pane,textvariable=self.vars['top_diagonal'],values=['/','\\'],width=6,state='readonly').grid(row=1,column=6)
        ttk.Label(pane,text='Фон').grid(row=0,column=7);ttk.Combobox(pane,textvariable=self.vars['background'],values=['#e9e9e9','#ffffff','transparent'],width=12,state='readonly').grid(row=1,column=7)
        bar=ttk.Frame(self.win,padding=(8,3));bar.pack(fill='x');self.updatebtn=ttk.Button(bar,text='Обновить',command=self.refresh);self.updatebtn.pack(side='left');self.savebtn=ttk.Button(bar,text='Экспорт PNG…',command=self.export,state='disabled');self.savebtn.pack(side='left',padx=4)
        ttk.Label(bar,text='Масштаб:').pack(side='left',padx=4);z=ttk.Combobox(bar,textvariable=self.zoom,values=['Вписать','100%','150%','200%'],state='readonly',width=10);z.pack(side='left');z.bind('<<ComboboxSelected>>',lambda e:self.show())
        self.status=ttk.Label(self.win,text='',padding=5);self.status.pack(side='bottom',fill='x')
        ttk.Label(self.win,text='* Доля шага сетки. Бисер 10/0: номинальный профиль 2,3 × 1,5 мм.\nСнимок рассчитанной схемы; ручные проколы не меняют траекторию нитей. Бэкстич и узелки условны.',padding=(8,3),wraplength=950).pack(side='bottom',fill='x')
        body=ttk.Frame(self.win);body.pack(fill='both',expand=True);self.canvas=tk.Canvas(body,bg='#e3e3e3',highlightthickness=0);xs=ttk.Scrollbar(body,orient='horizontal',command=self.canvas.xview);ys=ttk.Scrollbar(body,command=self.canvas.yview);self.canvas.configure(xscrollcommand=xs.set,yscrollcommand=ys.set);xs.pack(side='bottom',fill='x');ys.pack(side='right',fill='y');self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.show() if self.zoom.get()=='Вписать' else None)
        for variable in self.vars.values():variable.trace_add('write',self.changed)
        self.poll_id=self.win.after(80,self.poll);self.refresh()
    def changed(self,*_):
        if not self.working:
            self.savebtn.configure(state='disabled');self.status.configure(text='Параметры изменены — нажмите «Обновить».')
    def choose_color(self):
        col=colorchooser.askcolor(self.vars['base_color'].get(),parent=self.win)[1]
        if col:self.vars['base_color'].set(col)
    def options(self):
        c={k:v.get() for k,v in self.vars.items()}
        for k in ('bead_diameter','bead_length','thread_width','pixels_per_mm'):c[k]=float(c[k].replace(',','.'))
        return c
    def refresh(self):
        if self.working:return
        try:c=self.options()
        except ValueError as e:messagebox.showerror('Визуализация',str(e),parent=self.win);return
        self.working=True;self.updatebtn.configure(state='disabled');self.savebtn.configure(state='disabled');self.status.configure(text='Рендеринг…')
        result,q=self.result,self.q
        def work():
            try:q.put(('ok',vis.render(result,c),c))
            except Exception as e:q.put(('error',str(e),None))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        if self.closed:return
        try:
            kind,data,c=self.q.get_nowait();self.working=False;self.updatebtn.configure(state='normal')
            if kind=='ok':
                self.image=data;self.render_options=c;self.show();self.status.configure(text=f'{data.width} × {data.height} px • {data.info["actual_ppm"]:g} пикс/мм' + (' (автоподбор)' if data.info['actual_ppm']!=c['pixels_per_mm'] else ''));self.savebtn.configure(state='normal')
                # Editing during a render must not export a stale image silently.
                try:changed=self.options()!=c
                except ValueError:changed=True
                if changed:self.changed()
            else:self.status.configure(text='Ошибка рендеринга');messagebox.showerror('Визуализация',data,parent=self.win)
        except queue.Empty:pass
        self.poll_id=self.win.after(80,self.poll)
    def show(self):
        if self.image is None or self.closed:return
        w,h=self.image.size;z=self.zoom.get();factor=min(max(1,self.canvas.winfo_width()-16)/w,max(1,self.canvas.winfo_height()-16)/h,1) if z=='Вписать' else float(z.rstrip('%'))/100
        view=self.image.resize((max(1,round(w*factor)),max(1,round(h*factor))),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(view,master=self.win);self.canvas.delete('all');self.canvas.create_image(8,8,anchor='nw',image=self.photo);self.canvas.configure(scrollregion=(0,0,view.width+16,view.height+16))
    def export(self):
        if self.image is None or self.working or str(self.savebtn.cget('state'))=='disabled':return
        p=filedialog.asksaveasfilename(parent=self.win,defaultextension='.png',filetypes=[('PNG','*.png')]);
        if p:
            try:
                dpi=self.image.info['actual_ppm']*25.4;self.image.save(p,dpi=(dpi,dpi));self.status.configure(text='PNG сохранён: '+p)
            except Exception as e:messagebox.showerror('PNG',str(e),parent=self.win)
    def close(self):
        self.closed=True;self.win.after_cancel(self.poll_id);self.win.destroy()
