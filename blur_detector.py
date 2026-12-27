"""
سیستم تشخیص تاری تصویر (Blur Detection)
پروژه‌ی درس محیط‌های چندرسانه‌ای - یزدان مقدم

نصب:   pip install opencv-python numpy pillow
اجرا:  python blur_detector.py
"""
import os
import ctypes
import datetime
import tkinter as tk
from tkinter import filedialog, messagebox

import cv2
import numpy as np
from PIL import Image, ImageTk

# رنگ‌ها (حال‌وهوای تاریک‌خانه‌ی عکاسی)
BG, PANEL, CARD, LINE = "#101820", "#18232e", "#223140", "#34495c"
TEXT, MUTED, ACCENT = "#f2f5f7", "#93a5b5", "#f2b25c"
GOOD, WARN, BAD = "#5fd3a2", "#f5d35f", "#ff6b6b"
FONT = "Tahoma"


# ---------------- پردازش تصویر ----------------
def read_image(path):
    # cv2.imread مسیر فارسی را در ویندوز نمی‌خواند؛ برای همین از imdecode استفاده می‌کنیم
    return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)


def to_gray(img):
    """تصویر خاکستری با حداکثر ضلع 1000 تا عدد تاری عکس‌ها قابل مقایسه باشد"""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    s = 1000 / max(gray.shape)
    if s < 1:
        gray = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return gray


def analyze(img):
    g = to_gray(img)
    gx = cv2.Sobel(g, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_64F, 0, 1, ksize=3)
    return {
        "blur": cv2.Laplacian(g, cv2.CV_64F).var(),   # معیار اصلی تاری
        "sobel": float(np.mean(np.sqrt(gx ** 2 + gy ** 2))),
        "bright": float(g.mean()),
        "contrast": float(g.std()),
    }


def blur_map(img, thr):
    """تصویر را به بلوک تقسیم و وضوح هر بلوک را رنگی می‌کند"""
    g = to_gray(img)
    lap = cv2.Laplacian(g, cv2.CV_64F)
    base = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    color = base.copy()
    ys = np.linspace(0, g.shape[0], 9, dtype=int)
    xs = np.linspace(0, g.shape[1], 11, dtype=int)
    for y1, y2 in zip(ys[:-1], ys[1:]):
        for x1, x2 in zip(xs[:-1], xs[1:]):
            if y2 > y1 and x2 > x1:
                v = lap[y1:y2, x1:x2].var()
                c = (107, 107, 255) if v < thr else (95, 211, 245) if v < 2 * thr else (162, 211, 95)
                cv2.rectangle(color, (int(x1), int(y1)), (int(x2), int(y2)), c, -1)
    return cv2.addWeighted(base, 0.55, color, 0.45, 0)


def enhance(img, strength, denoise, use_clahe):
    out = img
    if denoise:  # حذف نویز با حفظ لبه‌ها
        out = cv2.bilateralFilter(out, 7, 40, 40)
    blurred = cv2.GaussianBlur(out, (0, 0), 2)
    out = cv2.addWeighted(out, 1 + strength, blurred, -strength, 0)  # شارپ‌کردن
    if use_clahe:  # بهبود کنتراست فقط روی کانال روشنایی
        lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)
        lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
        out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    return out


def verdict(v, thr):
    if v < thr:
        return "تصویر تار است و مناسب نیست", BAD
    if v < 2 * thr:
        return "مناسب اشتراک‌گذاری، نه چاپ", WARN
    return "تصویر واضح و مناسب است", GOOD


def sample_image():
    img = np.zeros((700, 1000, 3), np.uint8)
    img[:] = (60, 45, 35)
    for i in range(0, 1000, 40):
        cv2.line(img, (i, 0), (i, 700), (85, 65, 50), 1)
    cv2.circle(img, (260, 300), 150, (90, 178, 242), -1)
    cv2.rectangle(img, (520, 160), (860, 440), (162, 211, 95), -1)
    cv2.putText(img, "FOCUS TEST 123", (170, 600), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (245, 245, 245), 4)
    return img


# ---------------- رابط گرافیکی ----------------
class App:
    TABS = ["مقایسه‌ی کشویی", "کنار هم", "نقشه‌ی تاری", "لبه‌ها", "هیستوگرام"]

    def __init__(self, root):
        self.root = root
        root.title("وضوح‌سنج | تشخیص تاری تصویر")
        root.geometry("1280x760")
        root.minsize(1050, 700)
        root.configure(bg=BG)
        self.img = self.out = self.info = self.info_out = self.job = None
        self.name, self.tab, self.split = "", 0, 0.5
        self.cache, self.refs = {}, []
        self.thr = tk.IntVar(value=100)
        self.strength = tk.DoubleVar(value=1.2)
        self.denoise = tk.BooleanVar(value=False)
        self.clahe = tk.BooleanVar(value=False)
        self.build()

    def button(self, parent, text, cmd, primary=False):
        bg, fg = (ACCENT, BG) if primary else (CARD, TEXT)
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, relief="flat", bd=0,
                      font=(FONT, 10, "bold"), pady=7, cursor="hand2",
                      activebackground=LINE, activeforeground=TEXT)
        b.bind("<Enter>", lambda e: b.config(bg="#ffc67a" if primary else LINE))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        return b

    def build(self):
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=18, pady=(12, 6))
        tk.Label(head, text="وضوح‌سنج", font=(FONT, 22, "bold"), bg=BG, fg=ACCENT).pack(side="right")
        tk.Label(head, text="پروژه‌ی تشخیص تاری تصویر | یزدان مقدم", font=(FONT, 10),
                 bg=BG, fg=MUTED).pack(side="left")

        side = tk.Frame(self.root, bg=PANEL, width=330)
        side.pack(side="right", fill="y", padx=(0, 14), pady=(0, 14))
        side.pack_propagate(False)
        self.button(side, "انتخاب عکس", self.open_file, True).pack(fill="x", padx=14, pady=(12, 6))
        row = tk.Frame(side, bg=PANEL)
        row.pack(fill="x", padx=14)
        self.button(row, "عکس نمونه", lambda: self.load(sample_image(), "sample")).pack(
            side="right", expand=True, fill="x", padx=(3, 0))
        self.button(row, "تار کردن آزمایشی", self.make_blurry).pack(
            side="right", expand=True, fill="x", padx=(0, 3))

        self.gauge = tk.Canvas(side, height=128, bg=PANEL, highlightthickness=0)
        self.gauge.pack(fill="x", padx=14, pady=(8, 0))
        self.gauge.bind("<Configure>", lambda e: self.draw_gauge())
        self.result = tk.Label(side, text="یک عکس انتخاب کنید", font=(FONT, 11, "bold"),
                               bg=CARD, fg=MUTED, pady=8)
        self.result.pack(fill="x", padx=14)

        table = tk.Frame(side, bg=PANEL)
        table.pack(fill="x", padx=16, pady=6)
        table.columnconfigure(0, weight=1)
        self.values = []
        for i, name in enumerate(["واریانس لاپلاسین", "گرادیان سوبل", "روشنایی", "کنتراست", "ابعاد"]):
            tk.Label(table, text=name, font=(FONT, 9), bg=PANEL, fg=MUTED).grid(row=i, column=1, sticky="e")
            val = tk.Label(table, text="-", font=(FONT, 9, "bold"), bg=PANEL, fg=TEXT)
            val.grid(row=i, column=0, sticky="w")
            self.values.append(val)

        for text, var, lo, hi, res in [("آستانه‌ی تاری", self.thr, 20, 500, 5),
                                       ("شدت شارپ‌کردن", self.strength, 0, 3, 0.1)]:
            tk.Label(side, text=text, font=(FONT, 9), bg=PANEL, fg=TEXT).pack(anchor="e", padx=16)
            tk.Scale(side, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
                     command=self.schedule, bg=PANEL, fg=MUTED, troughcolor=CARD,
                     highlightthickness=0, bd=0, activebackground=ACCENT).pack(fill="x", padx=14)
        row = tk.Frame(side, bg=PANEL)
        row.pack(fill="x", padx=14, pady=4)
        for text, var in [("حذف نویز", self.denoise), ("بهبود کنتراست", self.clahe)]:
            tk.Checkbutton(row, text=text, variable=var, command=self.schedule, font=(FONT, 9),
                           bg=PANEL, fg=TEXT, selectcolor=CARD, activebackground=PANEL,
                           activeforeground=TEXT).pack(side="right", expand=True)
        row = tk.Frame(side, bg=PANEL)
        row.pack(fill="x", padx=14, pady=(4, 10))
        self.button(row, "ذخیره‌ی عکس", self.save_photo).pack(side="right", expand=True, fill="x", padx=(3, 0))
        self.button(row, "ذخیره‌ی گزارش", self.save_report).pack(side="right", expand=True, fill="x", padx=(0, 3))

        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=14, pady=(0, 14))
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x")
        self.tabs = []
        for i, name in enumerate(self.TABS):
            b = tk.Button(bar, text=name, font=(FONT, 10), relief="flat", bd=0, padx=14, pady=6,
                          cursor="hand2", command=lambda i=i: self.set_tab(i))
            b.pack(side="right", padx=(4, 0))
            self.tabs.append(b)
        self.view = tk.Canvas(main, bg=PANEL, highlightthickness=0)
        self.view.pack(fill="both", expand=True, pady=(8, 0))
        self.view.bind("<Configure>", lambda e: self.draw())
        self.view.bind("<Button-1>", self.drag)
        self.view.bind("<B1-Motion>", self.drag)
        self.set_tab(0)

    # ----- رویدادها -----
    def open_file(self):
        path = filedialog.askopenfilename(
            title="انتخاب عکس", filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.webp")])
        if not path:
            return
        try:
            img = read_image(path)
        except OSError:
            img = None
        if img is None:
            messagebox.showerror("خطا", "این فایل خوانده نشد. یک عکس سالم JPG یا PNG انتخاب کنید.")
            return
        self.load(img, os.path.basename(path))

    def load(self, img, name):
        self.img, self.name = img, name
        self.info = analyze(img)
        self.process()
        if self.info["blur"] < self.thr.get():
            messagebox.showwarning("هشدار کیفیت", "این تصویر تار است و برای چاپ مناسب نیست.")

    def make_blurry(self):
        if self.img is not None:
            k = max(9, max(self.img.shape[:2]) // 100) | 1  # اندازه‌ی کرنل باید فرد باشد
            self.load(cv2.GaussianBlur(self.img, (k, k), 0), "blurred_" + self.name)

    def schedule(self, *_):
        # با کمی تأخیر پردازش می‌کنیم تا اسلایدر روان بماند
        if self.job:
            self.root.after_cancel(self.job)
        self.job = self.root.after(250, self.process)

    def process(self):
        self.job = None
        if self.img is None:
            return
        self.out = enhance(self.img, self.strength.get(), self.denoise.get(), self.clahe.get())
        self.info_out = analyze(self.out)
        self.cache.clear()
        i = self.info
        h, w = self.img.shape[:2]
        data = [f"{i['blur']:.1f}", f"{i['sobel']:.1f}", f"{i['bright']:.1f}",
                f"{i['contrast']:.1f}", f"{w} × {h}"]
        for label, value in zip(self.values, data):
            label.config(text=value)
        text, color = verdict(i["blur"], self.thr.get())
        self.result.config(text=text, fg=color)
        self.draw_gauge()
        self.draw()

    def set_tab(self, i):
        self.tab = i
        for n, b in enumerate(self.tabs):
            b.config(bg=ACCENT if n == i else CARD, fg=BG if n == i else TEXT)
        self.draw()

    def drag(self, event):
        if self.tab == 0 and self.img is not None:
            x0, width = self.box
            self.split = min(1, max(0, (event.x - x0) / width))
            self.draw()

    # ----- رسم -----
    def draw_gauge(self):
        c = self.gauge
        c.delete("all")
        x = max(c.winfo_width(), 300) // 2
        area = (x - 72, 12, x + 72, 156)
        c.create_arc(area, start=0, extent=180, style="arc", width=14, outline=CARD)
        score, color = "-", MUTED
        if self.info:
            v, t = self.info["blur"], self.thr.get()
            score = round(100 * v / (v + t))  # عدد 50 یعنی دقیقاً روی آستانه
            color = verdict(v, t)[1]
            c.create_arc(area, start=180, extent=-max(1, score * 1.8), style="arc", width=14, outline=color)
        c.create_text(x, 72, text=score, font=(FONT, 28, "bold"), fill=color)
        c.create_text(x, 108, text="امتیاز وضوح از 100", font=(FONT, 9), fill=MUTED)

    def fit(self, key, img, w, h):
        """تبدیل تصویر OpenCV به تصویر PIL در اندازه‌ی کادر"""
        if (key, w, h) not in self.cache:
            s = min(w / img.shape[1], h / img.shape[0])
            size = (max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s)))
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            self.cache[(key, w, h)] = Image.fromarray(rgb).resize(size, Image.LANCZOS)
        return self.cache[(key, w, h)]

    def put(self, pil, x, y, caption=""):
        photo = ImageTk.PhotoImage(pil)
        self.refs.append(photo)  # نگه داشتن مرجع تا تصویر پاک نشود
        self.view.create_image(x, y, image=photo)
        if caption:
            self.view.create_text(x, y + pil.height // 2 + 18, text=caption,
                                  font=(FONT, 10, "bold"), fill=TEXT)

    def draw(self):
        c = self.view
        c.delete("all")
        self.refs = []
        W, H = c.winfo_width(), c.winfo_height()
        if W < 100 or H < 100:
            return
        if self.img is None:
            c.create_text(W // 2, H // 2 - 16, text="هنوز عکسی انتخاب نشده", font=(FONT, 18, "bold"), fill=TEXT)
            c.create_text(W // 2, H // 2 + 24, text="«انتخاب عکس» یا «عکس نمونه» را بزنید",
                          font=(FONT, 11), fill=MUTED)
            return
        w, h = W - 40, H - 76
        cx, cy = W // 2, H // 2 - 14
        if self.tab == 0:
            before = self.fit("in", self.img, w, h)
            mix = self.fit("out", self.out, w, h).copy()
            pw, ph = before.size
            sx = int(pw * self.split)
            if sx < pw:
                mix.paste(before.crop((sx, 0, pw, ph)), (sx, 0))  # راست: قبل، چپ: بعد
            self.box = (cx - pw // 2, pw)
            self.put(mix, cx, cy, "خط را بکشید:  راست = قبل  |  چپ = بعد")
            x, top = cx - pw // 2 + sx, cy - ph // 2
            c.create_line(x, top, x, top + ph, fill=ACCENT, width=3)
            c.create_oval(x - 15, cy - 15, x + 15, cy + 15, fill=ACCENT, outline="")
            c.create_text(x, cy, text="↔", font=(FONT, 12, "bold"), fill=BG)
        elif self.tab == 1:
            half = w // 2 - 8
            self.put(self.fit("in", self.img, half, h), W * 3 // 4, cy,
                     f"قبل از بهبود: {self.info['blur']:.1f}")
            self.put(self.fit("out", self.out, half, h), W // 4, cy,
                     f"بعد از بهبود: {self.info_out['blur']:.1f}")
        elif self.tab == 2:
            heat = blur_map(self.img, self.thr.get())
            self.put(self.fit("map", heat, w, h), cx, cy,
                     "قرمز: تار یا یکدست  |  زرد: متوسط  |  سبز: واضح")
        elif self.tab == 3:
            lap = cv2.convertScaleAbs(cv2.Laplacian(to_gray(self.img), cv2.CV_64F), alpha=3)
            self.put(self.fit("edge", cv2.cvtColor(lap, cv2.COLOR_GRAY2BGR), w, h), cx, cy,
                     "لبه‌های لاپلاسین: هرچه پررنگ‌تر، واضح‌تر")
        else:
            self.draw_histogram(W, H)

    def draw_histogram(self, W, H):
        hists = [cv2.calcHist([to_gray(im)], [0], None, [256], [0, 256]).ravel()
                 for im in (self.img, self.out)]
        top = max(h.max() for h in hists)
        for hist, color, name, y in zip(hists, (MUTED, ACCENT), ("قبل", "بعد"), (24, 48)):
            pts = []
            for i, v in enumerate(hist):
                pts += [40 + i * (W - 80) / 255, H - 50 - v / top * (H - 120)]
            self.view.create_line(pts, fill=color, width=2)
            self.view.create_text(W - 40, y, text=name, anchor="e", fill=color, font=(FONT, 11, "bold"))
        self.view.create_line(40, H - 50, W - 40, H - 50, fill=LINE)
        for val in (0, 128, 255):
            self.view.create_text(40 + val * (W - 80) / 255, H - 30, text=val, fill=MUTED)

    # ----- خروجی -----
    def ready(self):
        if self.img is None:
            messagebox.showinfo("راهنما", "اول یک عکس انتخاب کنید.")
            return False
        if self.job:  # اگر تنظیمات تازه عوض شده، همین الان اعمال شود
            self.root.after_cancel(self.job)
            self.process()
        return True

    def save_photo(self):
        if not self.ready():
            return
        path = filedialog.asksaveasfilename(defaultextension=".jpg", initialfile="enhanced.jpg",
                                            filetypes=[("JPEG", "*.jpg"), ("PNG", "*.png")])
        if path:
            ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", self.out)
            if ok:
                buf.tofile(path)
                messagebox.showinfo("ذخیره شد", "عکس بهبودیافته ذخیره شد.")

    def save_report(self):
        if not self.ready():
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="report.txt",
                                            filetypes=[("Text", "*.txt")])
        if not path:
            return
        t = self.thr.get()
        lines = ["گزارش تشخیص تاری تصویر",
                 f"تاریخ: {datetime.datetime.now():%Y-%m-%d %H:%M}",
                 f"نام فایل: {self.name}",
                 f"آستانه‌ی تاری: {t}", ""]
        for title, info in (("قبل از بهبود", self.info), ("بعد از بهبود", self.info_out)):
            lines += [title,
                      f"  واریانس لاپلاسین: {info['blur']:.1f}",
                      f"  گرادیان سوبل: {info['sobel']:.1f}",
                      f"  روشنایی: {info['bright']:.1f}",
                      f"  کنتراست: {info['contrast']:.1f}", ""]
        lines += [f"نتیجه برای تصویر اصلی: {verdict(self.info['blur'], t)[0]}",
                  "توجه: شارپ‌کردن، جزئیات ازدست‌رفته‌ی عکس تار را برنمی‌گرداند."]
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines))
        messagebox.showinfo("ذخیره شد", "گزارش ذخیره شد.")


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # وضوح بهتر در ویندوز
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    try:
        root.state("zoomed")
    except tk.TclError:
        pass
    root.mainloop()
