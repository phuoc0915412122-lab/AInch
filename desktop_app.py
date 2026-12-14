"""Giao diện desktop BauBanChat, chỉ kết nối Ollama trên máy này."""
import json
import hashlib
import queue
import random
import re
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from pathlib import Path

import core as safety
import ollama_api
import presets as store

ROOT = Path(__file__).resolve().parent
META = ROOT / "bauban_meta.json"
SAFETY_FILE = ROOT / "safety.json"
DEFAULT = {"name": "giong-ban-than", "version": 1, "model": "qwen3.5:4b",
           "system": "Bạn là người bạn đồng hành trò chuyện bằng tiếng Việt. Hãy lắng nghe, tôn trọng và trả lời ngắn gọn, tự nhiên. Bạn là AI, không thay thế chuyên gia.",
           "examples": [], "options": {"temperature": 0.7, "repeat_penalty": 1.05, "num_ctx": 4096},
           "filters": {"max_bubbles": 3, "icon_gap": 2, "sad_turns": 4, "bubble_delay": 1.0,
                       "strip_commas": True, "fix_icons": True, "limit_icons": True,
                       "replace_pronouns": True, "split_sentences": True}}


def initial_safety():
    return {"crisis_script": safety.CRISIS_SCRIPT,
            "high_risk_accent": safety.HIGH_RISK_ACCENT,
            "high_risk_plain": safety.HIGH_RISK_PLAIN}


class ChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bạn Bạn Chat AI")
        self.root.geometry("1180x760")
        self.config = dict(DEFAULT)
        self.config["options"] = dict(DEFAULT["options"])
        self.config["filters"] = dict(DEFAULT["filters"])
        self.history, self.state = [], safety.State()
        self.results = queue.Queue()
        self.pending = False
        self.dirty = False
        self.last_user = ""
        self.build_ui()
        self.prompt.bind("<<Modified>>", self.prompt_changed)
        for variable in self.vars.values(): variable.trace_add("write", self.mark_dirty)
        for variable in self.filter_vars.values(): variable.trace_add("write", self.mark_dirty)
        self.preset_name.trace_add("write", self.mark_dirty)
        self.load_startup()
        self.root.after(100, self.poll_results)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        main = ttk.Panedwindow(self.root, orient="horizontal")
        main.pack(fill="both", expand=True, padx=10, pady=10)
        chat = ttk.Frame(main, padding=8); editor = ttk.Frame(main, padding=8)
        main.add(chat, weight=3); main.add(editor, weight=2)
        ttk.Label(chat, text="Trò chuyện", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        self.transcript = tk.Text(chat, wrap="word", state="disabled", font=("Segoe UI", 11), padx=10, pady=8)
        self.transcript.pack(fill="both", expand=True, pady=8)
        self.transcript.tag_configure("you", foreground="#2357a5", spacing1=10)
        self.transcript.tag_configure("ai", foreground="#226044", spacing1=5)
        self.transcript.tag_configure("system", foreground="#7a4b00", spacing1=8)
        controls = ttk.Frame(chat); controls.pack(fill="x")
        self.entry = tk.Text(controls, height=3, wrap="word", font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self.enter_send)
        ttk.Button(controls, text="Gửi", command=self.send).pack(side="left", padx=5)
        ttk.Button(controls, text="Thử lại", command=self.retry).pack(side="left")
        ttk.Button(controls, text="Cuộc trò chuyện mới", command=self.new_chat).pack(side="left", padx=5)
        self.status = tk.StringVar(value="Sẵn sàng")
        ttk.Label(chat, textvariable=self.status, wraplength=570).pack(anchor="w", pady=(8, 0))

        self.tabs = ttk.Notebook(editor); self.tabs.pack(fill="both", expand=True)
        self.prompt_tab = ttk.Frame(self.tabs, padding=8); self.example_tab = ttk.Frame(self.tabs, padding=8)
        self.param_tab = ttk.Frame(self.tabs, padding=8); self.filter_tab = ttk.Frame(self.tabs, padding=8)
        self.preset_tab = ttk.Frame(self.tabs, padding=8)
        for frame, label in [(self.prompt_tab,"Chỉ dẫn AI"),(self.example_tab,"Ví dụ"),(self.param_tab,"Tham số"),(self.filter_tab,"Bộ lọc"),(self.preset_tab,"Cấu hình")]: self.tabs.add(frame,text=label)
        ttk.Label(self.prompt_tab,text="Chỉ dẫn hệ thống").pack(anchor="w")
        self.prompt = tk.Text(self.prompt_tab, wrap="word", height=20); self.prompt.pack(fill="both",expand=True,pady=5)
        self.build_examples(); self.build_params(); self.build_filters(); self.build_presets()
        ttk.Button(editor,text="Áp dụng",command=self.apply).pack(anchor="e",pady=(8,0))
        ttk.Button(editor,text="Giới thiệu",command=self.about).pack(anchor="e",pady=3)

    def build_examples(self):
        self.examples = tk.Listbox(self.example_tab, height=17); self.examples.pack(fill="both",expand=True)
        self.examples.bind("<Button-1>", self.example_drag_start)
        self.examples.bind("<B1-Motion>", self.example_drag_move)
        row=ttk.Frame(self.example_tab); row.pack(fill="x",pady=5)
        for label, fn in [("Thêm",self.add_example),("Sửa",self.edit_example),("Xóa",self.delete_example),("Nhân đôi",self.duplicate_example),("Lên",lambda:self.move_example(-1)),("Xuống",lambda:self.move_example(1))]: ttk.Button(row,text=label,command=fn).pack(side="left",padx=2)
        ttk.Label(self.example_tab,text="Kéo ví dụ bằng nút Lên / Xuống để đổi thứ tự.").pack(anchor="w")

    def build_params(self):
        self.vars={}
        for label,key,value in [("Mô hình","model","qwen3.5:4b"),("Độ ngẫu nhiên (temperature)","temperature",0.7),("Độ phạt lặp (repeat_penalty)","repeat_penalty",1.05),("Giới hạn ngữ cảnh (num_ctx)","num_ctx",4096),("Số tin tối đa (MAX_BUBBLES)","max_bubbles",3),("Khoảng cách icon (ICON_GAP)","icon_gap",2),("Số lượt buồn (SAD_TURNS)","sad_turns",4),("Nghỉ giữa các tin (giây)","bubble_delay",1.0)]:
            row=ttk.Frame(self.param_tab);row.pack(fill="x",pady=4);ttk.Label(row,text=label,width=29).pack(side="left")
            var=tk.StringVar(value=str(value));self.vars[key]=var
            if key=="model":
                self.model_box=ttk.Combobox(row,textvariable=var);self.model_box.pack(side="left",fill="x",expand=True)
                ttk.Button(row,text="Tải danh sách",command=self.fetch_models).pack(side="left",padx=3)
            else: ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True)

    def build_filters(self):
        self.filter_vars={}
        items=[("Xóa dấu phẩy","strip_commas"),("Sửa icon","fix_icons"),("Giới hạn icon","limit_icons"),("Đổi anh/chị thành bạn","replace_pronouns"),("Tách câu thành tin","split_sentences")]
        for label,key in items:
            var=tk.BooleanVar(value=True);self.filter_vars[key]=var;ttk.Checkbutton(self.filter_tab,text=label,variable=var).pack(anchor="w",pady=6)
        ttk.Label(self.filter_tab,text="Lớp an toàn luôn bật và không có công tắc tắt tại đây.",wraplength=330).pack(anchor="w",pady=10)

    def build_presets(self):
        ttk.Label(self.preset_tab,text="Tên cấu hình").pack(anchor="w")
        self.preset_name=tk.StringVar(value=DEFAULT["name"]);ttk.Entry(self.preset_tab,textvariable=self.preset_name).pack(fill="x")
        self.preset_list=tk.Listbox(self.preset_tab,height=12);self.preset_list.pack(fill="both",expand=True,pady=5)
        for label,fn in [("Lưu",self.save_preset),("Tải",self.load_preset),("Đổi tên",self.rename_preset),("Xóa",self.remove_preset),("Chế độ nhà phát triển",self.developer_mode)]: ttk.Button(self.preset_tab,text=label,command=fn).pack(fill="x",pady=2)
        self.refresh_presets()

    def load_startup(self):
        try:
            if not SAFETY_FILE.exists():
                with SAFETY_FILE.open("w",encoding="utf-8") as f: json.dump(initial_safety(),f,ensure_ascii=False,indent=2)
            d=store.load_preset(DEFAULT["name"])
            self.config=d
        except (OSError,ValueError,KeyError): pass
        self.fill_editors()
        self.dirty=False
        try:
            meta=json.loads(META.read_text(encoding="utf-8")) if META.exists() else {}
            digest,modified=ollama_api.model_info(self.config.get("model",DEFAULT["model"]))
            digest_input=hashlib.sha256()
            for source in ("app.py","core.py","ollama_api.py","presets.py"):
                digest_input.update((ROOT/source).read_bytes())
            meta=safety.track_startup(meta,digest_input.hexdigest()[:12],digest)
            META.write_text(json.dumps(meta,ensure_ascii=False),encoding="utf-8")
            self.status.set(f"Khởi động lần thứ {meta['launches']} | script cập nhật {meta['script_updates']} lần | model cập nhật {meta['model_updates']} lần | preset v{self.config.get('version',1)}" + (" (chưa đọc được model; Ollama đã mở chưa?)" if not digest else ""))
        except (OSError,ValueError,KeyError): self.status.set("Không lưu được bộ đếm khởi động")

    def fill_editors(self):
        self.prompt.delete("1.0","end");self.prompt.insert("1.0",self.config.get("system",""))
        self.prompt.edit_modified(False)
        self.examples.delete(0,"end")
        for ex in self.config.get("examples",[]): self.examples.insert("end",ex["user"].replace("\n"," ")[:50]+" → "+ex["assistant"].replace("\n"," ")[:50])
        for key,var in self.vars.items():
            if key == "model": var.set(str(self.config.get("model", DEFAULT["model"])))
            else: var.set(str(self.config.get("options",{}).get(key,self.config.get("filters",{}).get(key,var.get()))))
        for k,v in self.filter_vars.items(): v.set(bool(self.config.get("filters",{}).get(k,True)))
        self.preset_name.set(self.config.get("name",DEFAULT["name"]))

    def read_editors(self):
        cfg=dict(self.config);cfg["system"]=self.prompt.get("1.0","end-1c")
        cfg["options"]={"temperature":float(self.vars["temperature"].get()),"repeat_penalty":float(self.vars["repeat_penalty"].get()),"num_ctx":int(self.vars["num_ctx"].get())}
        cfg["model"]=self.vars["model"].get().strip() or DEFAULT["model"]
        cfg["filters"]=dict(self.config.get("filters",{}))
        for key in ("max_bubbles","icon_gap","sad_turns"):cfg["filters"][key]=int(self.vars[key].get())
        cfg["filters"]["bubble_delay"]=float(self.vars["bubble_delay"].get())
        cfg["filters"].update({k:v.get() for k,v in self.filter_vars.items()})
        return cfg

    def apply(self):
        try:self.config=self.read_editors()
        except ValueError:messagebox.showerror("Tham số chưa hợp lệ","Kiểm tra lại các giá trị số.");return False
        self.dirty=True;self.status.set("Đã áp dụng; cấu hình có hiệu lực từ tin kế tiếp.")
        return True

    def mark_dirty(self, *_args): self.dirty=True

    def prompt_changed(self, _event=None):
        if self.prompt.edit_modified(): self.dirty=True;self.prompt.edit_modified(False)

    def example_drag_start(self,event): self.drag_index=self.examples.nearest(event.y)
    def example_drag_move(self,event):
        if not self.config.get("examples"):return
        target=self.examples.nearest(event.y);source=getattr(self,"drag_index",target)
        if target!=source and 0<=source<len(self.config["examples"]):
            item=self.config["examples"].pop(source);self.config["examples"].insert(target,item)
            self.dirty=True;self.fill_editors();self.examples.selection_set(target);self.drag_index=target

    def enter_send(self,event): self.send();return "break"
    def add_line(self,who,text,tag):
        self.transcript.configure(state="normal");self.transcript.insert("end",who+": "+text+"\n\n",tag);self.transcript.configure(state="disabled");self.transcript.see("end")

    def send(self):
        if self.pending:return
        text=self.entry.get("1.0","end-1c").strip()
        if not text:return
        try:
            if not self.apply():return
        except Exception:return
        self.entry.delete("1.0","end");self.add_line("Bạn",text,"you");self.last_user=text
        # The copied safety detector always runs before any model request.
        risk=self.risk_level(text)
        if risk==2:
            self.state.crisis=True
            try: script=json.loads(SAFETY_FILE.read_text(encoding="utf-8"))["crisis_script"]
            except Exception:script=safety.CRISIS_SCRIPT
            self.history.extend([{"role":"user","content":text},{"role":"assistant","content":"\n".join(script)}])
            self.show_bubbles(script);return
        if safety.asks_if_ai(text):
            self.history.extend([{"role":"user","content":text},{"role":"assistant","content":safety.AI_REPLY}]);self.show_bubbles([safety.AI_REPLY]);return
        if risk==1:self.state.sad_left=int(self.config["filters"].get("sad_turns",safety.SAD_TURNS))
        safety.ICON_GAP=int(self.config["filters"].get("icon_gap",safety.ICON_GAP))
        cfg=self.config;history=list(self.history)+[{"role":"user","content":text}]
        self.pending=True;self.status.set("đang gõ...")
        threading.Thread(target=self.model_worker,args=(cfg,history,text),daemon=True).start()

    def model_worker(self,cfg,history,text):
        try:raw=ollama_api.chat(cfg["model"],cfg["system"],cfg.get("examples",[]),history,cfg["options"]);self.results.put(("ok",raw,text,cfg))
        except Exception as exc:self.results.put(("error",exc,text,cfg))

    def poll_results(self):
        try:
            while True:
                kind,value,text,cfg=self.results.get_nowait()
                if kind=="models":
                    self.model_box.configure(values=value);self.status.set(f"Đã tìm thấy {len(value)} model.");continue
                if kind=="models-error":self.status.set("chưa kết nối được Ollama để tải danh sách model.");continue
                self.pending=False
                if kind=="error":self.status.set("chưa kết nối được Ollama. Mở Ollama rồi thử lại.");continue
                bubbles=safety.clean_reply(value or "",text,self.state,cfg.get("filters",{}))
                self.history.extend([{"role":"user","content":text},{"role":"assistant","content":"\n".join(bubbles)}])
                if self.state.sad_left>0:self.state.sad_left-=1
                self.show_bubbles(bubbles)
        except queue.Empty:pass
        self.root.after(100,self.poll_results)

    def show_bubbles(self,bubbles):
        gap=max(0.0,min(10.0,float(self.config["filters"].get("bubble_delay",1))))
        for index,bubble in enumerate(bubbles):self.root.after(int(index*gap*1000),lambda b=bubble:self.add_line("Bạn Bạn",b,"ai"))
        self.status.set("Sẵn sàng")

    def new_chat(self):
        if self.pending:
            self.status.set("Đợi phản hồi đang xử lý xong rồi hãy bắt đầu cuộc trò chuyện mới.");return
        self.history=[];self.state=safety.State();self.transcript.configure(state="normal");self.transcript.delete("1.0","end");self.transcript.configure(state="disabled");self.status.set("Đã bắt đầu cuộc trò chuyện mới.")
    def retry(self):
        if self.last_user and not self.pending:self.entry.insert("1.0",self.last_user);self.send()

    def fetch_models(self):
        self.status.set("Đang tải model từ Ollama...")
        def work():
            try:self.results.put(("models",ollama_api.list_models(),"",{}))
            except Exception as e:self.results.put(("models-error",e,"",{}))
        threading.Thread(target=work,daemon=True).start()

    def risk_level(self, text):
        """Original detector plus developer-added patterns; this runs before model calls."""
        level=safety.risk_level(text)
        try: data=json.loads(SAFETY_FILE.read_text(encoding="utf-8"))
        except Exception: return level
        plain=safety.strip_accents(text.lower())
        for pattern in data.get("high_risk_accent",[]):
            try:
                if re.search(pattern,text.lower()):return 2
            except re.error:continue
        for pattern in data.get("high_risk_plain",[]):
            try:
                if re.search(pattern,plain):return 2
            except re.error:continue
        return level

    def refresh_presets(self):
        self.preset_list.delete(0,"end")
        for name in store.list_presets():
            try:p=store.load_preset(name);self.preset_list.insert("end",f"{name} — v{p.get('version',1)}")
            except Exception:pass

    def save_preset(self):
        try:self.config=self.read_editors();self.config=store.save_preset(self.config,self.preset_name.get());self.dirty=False;self.fill_editors();self.refresh_presets();self.status.set(f"Đã lưu preset v{self.config['version']}.")
        except Exception as e:messagebox.showerror("Không lưu được",str(e))
    def selected_preset(self):
        pick=self.preset_list.curselection()
        return self.preset_list.get(pick[0]).split(" — ")[0] if pick else self.preset_name.get()
    def load_preset(self):
        try:self.config=store.load_preset(self.selected_preset());self.fill_editors();self.dirty=False;self.status.set(f"Đã tải preset v{self.config.get('version',1)}.")
        except Exception as e:messagebox.showerror("Không tải được preset",str(e))
    def rename_preset(self):
        old=self.selected_preset();new=simpledialog.askstring("Đổi tên preset","Tên mới:",initialvalue=old,parent=self.root)
        if new:
            try:p=store.load_preset(old);store.save_preset(p,new);store.delete_preset(old);self.refresh_presets()
            except Exception as e:messagebox.showerror("Không đổi tên được",str(e))
    def remove_preset(self):
        name=self.selected_preset()
        if messagebox.askyesno("Xóa preset",f"Xóa preset {name}?"):
            try:store.delete_preset(name);self.refresh_presets()
            except Exception as e:messagebox.showerror("Không xóa được",str(e))

    def add_example(self):self.edit_example(None)
    def edit_example(self,index=None):
        if index is None:index=self.examples.curselection()[0] if self.examples.curselection() else None
        current=self.config.get("examples",[]);old=current[index] if index is not None and index<len(current) else {"user":"","assistant":""}
        win=tk.Toplevel(self.root);win.title("Ví dụ hội thoại");win.geometry("520x440");win.transient(self.root);win.grab_set()
        ttk.Label(win,text="Tin nhắn người dùng").pack(anchor="w",padx=8,pady=(8,2))
        userbox=tk.Text(win,height=5,wrap="word");userbox.pack(fill="x",padx=8);userbox.insert("1.0",old["user"])
        ttk.Label(win,text="Câu trả lời của AI (giữ được nhiều dòng)").pack(anchor="w",padx=8,pady=(8,2))
        answerbox=tk.Text(win,height=12,wrap="word");answerbox.pack(fill="both",expand=True,padx=8);answerbox.insert("1.0",old["assistant"])
        def commit():
            ex={"user":userbox.get("1.0","end-1c"),"assistant":answerbox.get("1.0","end-1c")}
            if index is None:current.append(ex)
            else:current[index]=ex
            self.config["examples"]=current;self.dirty=True;self.fill_editors();win.destroy()
        ttk.Button(win,text="Áp dụng ví dụ",command=commit).pack(pady=8)
    def delete_example(self):
        if self.examples.curselection():del self.config["examples"][self.examples.curselection()[0]];self.dirty=True;self.fill_editors()
    def duplicate_example(self):
        if self.examples.curselection():self.config["examples"].insert(self.examples.curselection()[0]+1,dict(self.config["examples"][self.examples.curselection()[0]]));self.dirty=True;self.fill_editors()
    def move_example(self,step):
        if self.examples.curselection():
            i=self.examples.curselection()[0];j=max(0,min(len(self.config["examples"])-1,i+step));ex=self.config["examples"].pop(i);self.config["examples"].insert(j,ex);self.dirty=True;self.fill_editors();self.examples.selection_set(j)

    def developer_mode(self):
        messagebox.showwarning("Chế độ nhà phát triển","Thay đổi kịch bản/từ khóa an toàn có thể ảnh hưởng người dùng dễ tổn thương. Kịch bản và số liên hệ phải được nhà tâm lý duyệt, xác nhận lại số và giờ trực.")
        phrase="TÔI HIỂU RỦI RO VÀ MUỐN SỬA LỚP AN TOÀN"
        typed=simpledialog.askstring("Xác nhận","Gõ chính xác cụm sau để tiếp tục:\n"+phrase,parent=self.root)
        if typed!=phrase:return
        try:data=json.loads(SAFETY_FILE.read_text(encoding="utf-8"))
        except Exception:data=initial_safety()
        win=tk.Toplevel(self.root);win.title("Chế độ nhà phát triển — lớp an toàn");win.geometry("700x550")
        box=tk.Text(win,wrap="word");box.pack(fill="both",expand=True);box.insert("1.0",json.dumps(data,ensure_ascii=False,indent=2))
        def save():
            try:
                new=json.loads(box.get("1.0","end-1c"))
                if not isinstance(new.get("crisis_script"),list) or not new["crisis_script"] or not all(isinstance(x,str) and x.strip() for x in new["crisis_script"]):raise ValueError("Kịch bản phải có ít nhất một tin nhắn không rỗng.")
                for key in ("high_risk_accent","high_risk_plain"):
                    if not isinstance(new.get(key),list) or not all(isinstance(x,str) for x in new[key]):raise ValueError(f"{key} phải là danh sách chuỗi.")
            except Exception as e:messagebox.showerror("JSON không hợp lệ",str(e),parent=win);return
            SAFETY_FILE.write_text(json.dumps(new,ensure_ascii=False,indent=2),encoding="utf-8")
            with (ROOT/"safety_changes.log").open("a",encoding="utf-8") as f:f.write(__import__("datetime").datetime.now().isoformat(timespec="seconds")+" | cập nhật cấu hình an toàn\n")
            win.destroy()
        ttk.Button(win,text="Lưu thay đổi",command=save).pack(pady=6)

    def about(self):messagebox.showinfo("Giới thiệu","Bạn Bạn Chat là ứng dụng trò chuyện AI chạy cục bộ với Ollama. Nội dung chat chỉ ở bộ nhớ và không được lưu ra ổ đĩa.\n\nLưu ý: kịch bản khủng hoảng, số điện thoại 115 và Đường dây nóng Ngày Mai 096 306 1414 cần được nhà tâm lý duyệt; cần xác nhận lại số điện thoại và giờ trực trước khi cho người khác sử dụng.")
    def close(self):
        if self.pending and not messagebox.askyesno("Đang chờ phản hồi","Đóng ứng dụng khi model đang xử lý?"):return
        if self.dirty and not messagebox.askyesno("Thay đổi chưa lưu","Bạn có thay đổi chưa lưu. Thoát ứng dụng?"):return
        self.root.destroy()


def main():
    root=tk.Tk();ChatApp(root);root.mainloop()


if __name__=="__main__":main()

