#!/usr/bin/env python3
"""
GamePack - ضاغط مجلدات الألعاب (بما فيها ملفات .bin) بأقصى درجة ضغط.

بدون وسائط: تفتح الواجهة الرسومية العربية.
سطر الأوامر:
    gamepack c <مجلد> <أرشيف>    ضغط
    gamepack x <أرشيف> <وجهة>    فك الضغط
    gamepack t <أرشيف>           فحص السلامة
"""
import os
import sys
import shutil
import subprocess
import tarfile
import lzma
import threading

DICT_MB = 512  # حجم القاموس: كل ما كبر زاد الضغط وزاد استهلاك الرام


def _base_dirs():
    dirs = []
    if getattr(sys, "frozen", False):
        dirs.append(getattr(sys, "_MEIPASS", ""))
        dirs.append(os.path.dirname(sys.executable))
    dirs.append(os.path.dirname(os.path.abspath(__file__)))
    return [d for d in dirs if d]


def find_7z():
    # أولاً النسخة المرفقة مع البرنامج
    for d in _base_dirs():
        for n in ("7z.exe", "7z", "7zz"):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    for name in ("7z", "7za", "7zz"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\7-Zip\7z.exe",
              r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if os.path.exists(p):
            return p
    return None


def _run(cmd, log, cwd=None):
    flags = 0x08000000 if os.name == "nt" else 0  # بدون نافذة كونسول
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            errors="replace", creationflags=flags)
    for line in proc.stdout:
        line = line.strip()
        if line:
            log(line)
    if proc.wait() != 0:
        raise RuntimeError("فشلت العملية (كود الخطأ %d)" % proc.returncode)


def _size(path):
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def compress(src, out, log=print, dict_mb=DICT_MB):
    src = os.path.abspath(src)
    out = os.path.abspath(out)
    if not os.path.isdir(src):
        raise ValueError("المجلد غير موجود: " + src)
    exe = find_7z()
    if exe:
        if not out.lower().endswith(".7z"):
            out += ".7z"
        if os.path.exists(out):
            os.remove(out)
        log("جاري الضغط... العملية ممكن تاخذ وقت طويل حسب حجم اللعبة")
        _run([exe, "a", "-t7z", "-mx=9", "-m0=lzma2", "-md=%dm" % dict_mb,
              "-mfb=273", "-ms=on", "-mmt=on", "-bsp1", out, "*"], log, cwd=src)
        log("جاري فحص سلامة الأرشيف...")
        _run([exe, "t", out], log)
    else:
        log("تنبيه: محرك 7-Zip غير موجود، سيتم استعمال بايثون (أبطأ).")
        if not out.lower().endswith(".tar.xz"):
            out += ".tar.xz"
        filt = [{"id": lzma.FILTER_LZMA2,
                 "preset": 9 | lzma.PRESET_EXTREME,
                 "dict_size": dict_mb << 20}]
        with open(out, "wb") as raw, \
                lzma.LZMAFile(raw, "wb", format=lzma.FORMAT_XZ,
                              check=lzma.CHECK_CRC64, filters=filt) as xz, \
                tarfile.open(fileobj=xz, mode="w|") as tar:
            for root, _, files in os.walk(src):
                for f in files:
                    full = os.path.join(root, f)
                    arc = os.path.relpath(full, src)
                    log("ضغط: " + arc)
                    tar.add(full, arcname=arc, recursive=False)
    a, b = _size(src), os.path.getsize(out)
    log("الحجم الأصلي: %.2f جيجا | بعد الضغط: %.2f جيجا | النسبة: %.1f%%"
        % (a / 2**30, b / 2**30, 100 * b / max(a, 1)))
    log("تم الحفظ في: " + out)
    return out


def extract(arc, dest, log=print):
    arc = os.path.abspath(arc)
    dest = os.path.abspath(dest)
    if not os.path.isfile(arc):
        raise ValueError("الأرشيف غير موجود: " + arc)
    os.makedirs(dest, exist_ok=True)
    log("جاري فك الضغط...")
    if arc.lower().endswith(".7z"):
        exe = find_7z()
        if not exe:
            raise RuntimeError("فك ملفات 7z يحتاج محرك 7-Zip.")
        _run([exe, "x", arc, "-o" + dest, "-y", "-bsp1"], log)
    else:
        with lzma.LZMAFile(arc) as xz, tarfile.open(fileobj=xz, mode="r|") as tar:
            try:
                tar.extractall(dest, filter="data")
            except TypeError:
                tar.extractall(dest)
    log("تم فك الضغط إلى: " + dest)


def test(arc, log=print):
    log("جاري فحص الأرشيف...")
    if arc.lower().endswith(".7z"):
        exe = find_7z()
        if not exe:
            raise RuntimeError("الفحص يحتاج محرك 7-Zip.")
        _run([exe, "t", arc], log)
    else:
        with lzma.LZMAFile(arc) as xz:
            while xz.read(1 << 24):
                pass
    log("الأرشيف سليم.")


# ----------------------------- الواجهة العربية -----------------------------
def gui():
    import tkinter as tk
    from tkinter import filedialog, ttk, messagebox

    root = tk.Tk()
    root.title("GamePack - ضاغط الألعاب")
    root.geometry("760x560")
    root.minsize(640, 480)
    font = ("Tahoma", 10)
    style = ttk.Style()
    style.configure(".", font=font)

    mode = tk.StringVar(value="c")
    src = tk.StringVar()
    dst = tk.StringVar()
    dmb = tk.IntVar(value=DICT_MB)

    main = ttk.Frame(root, padding=12)
    main.pack(fill="both", expand=True)
    main.columnconfigure(1, weight=1)

    # الأزرار على اليمين لأن الواجهة عربية
    modes = ttk.Frame(main)
    modes.grid(row=0, column=0, columnspan=2, sticky="e")
    for text, val in (("فحص السلامة", "t"), ("فك الضغط", "x"), ("ضغط مجلد", "c")):
        ttk.Radiobutton(modes, text=text, variable=mode, value=val,
                        command=lambda: refresh()).pack(side="left", padx=8)

    lbl_src = ttk.Label(main, anchor="e", justify="right")
    lbl_src.grid(row=1, column=0, columnspan=2, sticky="e", pady=(12, 2))
    ttk.Button(main, text="استعراض", command=lambda: pick_src()).grid(row=2, column=0, padx=(0, 6))
    ttk.Entry(main, textvariable=src, justify="right", font=font).grid(row=2, column=1, sticky="we")

    lbl_dst = ttk.Label(main, anchor="e", justify="right")
    lbl_dst.grid(row=3, column=0, columnspan=2, sticky="e", pady=(12, 2))
    btn_dst = ttk.Button(main, text="استعراض", command=lambda: pick_dst())
    btn_dst.grid(row=4, column=0, padx=(0, 6))
    ent_dst = ttk.Entry(main, textvariable=dst, justify="right", font=font)
    ent_dst.grid(row=4, column=1, sticky="we")

    dict_row = ttk.Frame(main)
    dict_row.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
    ttk.Label(dict_row, text="حجم القاموس (ميجا) - الأكبر أقوى ضغط وأكثر استهلاك للرام:").pack(side="right")
    cmb = ttk.Combobox(dict_row, textvariable=dmb, values=[64, 128, 256, 512, 1024],
                       width=6, state="readonly")
    cmb.pack(side="right", padx=6)

    bar = ttk.Progressbar(main, mode="indeterminate")
    bar.grid(row=6, column=0, columnspan=2, sticky="we", pady=10)

    box = tk.Text(main, height=14, state="disabled", font=font, wrap="word")
    box.tag_configure("rtl", justify="right")
    box.grid(row=7, column=0, columnspan=2, sticky="nsew")
    main.rowconfigure(7, weight=1)

    btn = ttk.Button(main, text="ابدأ")
    btn.grid(row=8, column=0, columnspan=2, pady=10)

    def refresh():
        m = mode.get()
        src.set("")
        dst.set("")
        state = "normal"
        if m == "c":
            lbl_src.config(text="مجلد اللعبة المراد ضغطه:")
            lbl_dst.config(text="مكان حفظ الأرشيف المضغوط:")
        elif m == "x":
            lbl_src.config(text="الأرشيف المضغوط:")
            lbl_dst.config(text="المجلد الذي سيتم فك الضغط فيه:")
        else:
            lbl_src.config(text="الأرشيف المراد فحصه:")
            lbl_dst.config(text="(غير مطلوب)")
            state = "disabled"
        ent_dst.config(state=state)
        btn_dst.config(state=state)
        cmb.config(state="readonly" if m == "c" else "disabled")

    def pick_src():
        if mode.get() == "c":
            p = filedialog.askdirectory(title="اختر مجلد اللعبة")
        else:
            p = filedialog.askopenfilename(title="اختر الأرشيف",
                                           filetypes=[("أرشيف", "*.7z *.xz"), ("الكل", "*.*")])
        if p:
            src.set(os.path.normpath(p))

    def pick_dst():
        if mode.get() == "c":
            p = filedialog.asksaveasfilename(title="حفظ الأرشيف", defaultextension=".7z",
                                             filetypes=[("أرشيف 7z", "*.7z")])
        else:
            p = filedialog.askdirectory(title="اختر مجلد الوجهة")
        if p:
            dst.set(os.path.normpath(p))

    def log(msg):
        def w():
            box.config(state="normal")
            box.insert("end", msg + "\n", "rtl")
            box.see("end")
            box.config(state="disabled")
        root.after(0, w)

    def work():
        ok = True
        try:
            m = mode.get()
            if m == "c":
                compress(src.get(), dst.get(), log, dmb.get())
            elif m == "x":
                extract(src.get(), dst.get(), log)
            else:
                test(src.get(), log)
            root.after(0, lambda: messagebox.showinfo("GamePack", "انتهت العملية بنجاح"))
        except Exception as e:
            ok = False
            log("خطأ: %s" % e)
            root.after(0, lambda: messagebox.showerror("GamePack", "حدث خطأ:\n%s" % e))
        finally:
            root.after(0, bar.stop)
            root.after(0, lambda: btn.config(state="normal"))

    def start():
        m = mode.get()
        if not src.get() or (m != "t" and not dst.get()):
            messagebox.showwarning("GamePack", "اختار المصدر والوجهة أولاً")
            return
        btn.config(state="disabled")
        bar.start(12)
        threading.Thread(target=work, daemon=True).start()

    btn.config(command=start)
    refresh()
    if not find_7z():
        log("تنبيه: محرك 7-Zip غير موجود. بدونه الضغط أبطأ وأضعف.")
    root.mainloop()


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if not a:
            gui()
        elif a[0] == "c" and len(a) == 3:
            compress(a[1], a[2])
        elif a[0] == "x" and len(a) == 3:
            extract(a[1], a[2])
        elif a[0] == "t" and len(a) == 2:
            test(a[1])
        else:
            print(__doc__)
    except Exception as e:
        print("خطأ:", e)
        sys.exit(1)
