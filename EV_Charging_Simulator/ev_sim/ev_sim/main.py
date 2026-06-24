"""
main.py
========
محاكي محطة شحن سيارات كهربائية ذكية - مشروع جامعي في نظم التشغيل.

يحتوي على 6 واجهات (Tabs):
1. Dashboard                  - نظرة عامة + إحصائيات + موارد النظام (psutil)
2. Charging Station View      - عرض حي لمنافذ الشحن والسيارات (Threads + Resources)
3. Synchronization Lab        - Locks / Semaphores / Condition Variables
4. Race Condition Demonstration
5. Deadlock Simulation
6. Scheduling Visualizer       - FCFS / SJF / Round Robin / Priority

تشغيل:
    python3 main.py
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import multiprocessing
import queue
import time
import random

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from core.simulation import (
    ChargingStation, StationDB, CarJob, CarState, SchedulingPolicy,
    ChargingScheduler, CarChargingThread, SimSpeed,
    generate_random_car, system_monitor_process
)


# =============================================================================
#   ألوان السمات (Dark / Light)
# =============================================================================
THEMES = {
    "dark": {
        "bg": "#1e1e2e", "panel": "#27293d", "fg": "#e6e6f0",
        "accent": "#4cc9f0", "good": "#4ade80", "warn": "#fbbf24",
        "bad": "#f87171", "grid": "#3a3d5c", "subtle": "#9ca0c0",
        "tree_bg": "#27293d", "tree_field": "#1e1e2e"
    },
    "light": {
        "bg": "#f4f6fb", "panel": "#ffffff", "fg": "#1f2430",
        "accent": "#2563eb", "good": "#16a34a", "warn": "#d97706",
        "bad": "#dc2626", "grid": "#d6dbe5", "subtle": "#6b7280",
        "tree_bg": "#ffffff", "tree_field": "#f4f6fb"
    }
}


# =============================================================================
#   التطبيق الرئيسي
# =============================================================================
class EVChargingApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("⚡ محاكي محطة شحن السيارات الكهربائية الذكية | OS Concepts Simulator")
        self.geometry("1320x820")
        self.minsize(1100, 700)

        self.theme_name = "dark"
        self.theme = THEMES[self.theme_name]

        # ---------------- البنية التحتية للمحاكاة ----------------
        self.event_queue = queue.Queue()
        self.db = StationDB("station.db")
        self.station = ChargingStation(num_ports=6, db=self.db, event_queue=self.event_queue)
        self.scheduler = ChargingScheduler(SchedulingPolicy.FCFS)

        self.cars: dict[int, CarJob] = {}
        self.car_threads: dict[int, CarChargingThread] = {}
        self.next_car_id = 1

        # عملية مراقبة موارد النظام (multiprocessing + psutil)
        self.mp_queue = multiprocessing.Queue()
        self.mp_stop = multiprocessing.Event()
        self.monitor_proc = multiprocessing.Process(
            target=system_monitor_process, args=(self.mp_queue, self.mp_stop), daemon=True
        )
        self.monitor_proc.start()

        self.cpu_history = []
        self.mem_history = []
        self.energy_history = []
        self.time_history = []

        # ---------------- بناء الواجهة ----------------
        self._build_style()
        self._build_top_bar()
        self._build_tabs()
        self._build_status_bar()

        # ---------------- حلقات التحديث الدورية ----------------
        self.after(200, self._poll_events)
        self.after(500, self._poll_system_monitor)
        self.after(1000, self._update_charts)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # =========================================================================
    #   الأنماط والثيمات
    # =========================================================================
    def _build_style(self):
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self._apply_theme()

    def _apply_theme(self):
        t = self.theme
        self.configure(bg=t["bg"])

        self.style.configure(".", background=t["bg"], foreground=t["fg"],
                              fieldbackground=t["panel"], font=("Segoe UI", 10))
        self.style.configure("TFrame", background=t["bg"])
        self.style.configure("Panel.TFrame", background=t["panel"])
        self.style.configure("TLabel", background=t["bg"], foreground=t["fg"])
        self.style.configure("Panel.TLabel", background=t["panel"], foreground=t["fg"])
        self.style.configure("Title.TLabel", background=t["bg"], foreground=t["accent"],
                              font=("Segoe UI", 16, "bold"))
        self.style.configure("Sub.TLabel", background=t["panel"], foreground=t["subtle"],
                              font=("Segoe UI", 9))
        self.style.configure("TButton", background=t["panel"], foreground=t["fg"],
                              padding=6)
        self.style.map("TButton", background=[("active", t["accent"])])
        self.style.configure("Accent.TButton", background=t["accent"], foreground="#0b0b15")
        self.style.configure("TNotebook", background=t["bg"], borderwidth=0)
        self.style.configure("TNotebook.Tab", background=t["panel"], foreground=t["fg"],
                              padding=(14, 8), font=("Segoe UI", 10, "bold"))
        self.style.map("TNotebook.Tab",
                        background=[("selected", t["accent"])],
                        foreground=[("selected", "#0b0b15")])
        self.style.configure("Treeview", background=t["tree_bg"], fieldbackground=t["tree_field"],
                              foreground=t["fg"], rowheight=26, borderwidth=0)
        self.style.configure("Treeview.Heading", background=t["panel"], foreground=t["accent"],
                              font=("Segoe UI", 10, "bold"))
        self.style.configure("Horizontal.TScale", background=t["bg"])
        self.style.configure("TCombobox", fieldbackground=t["panel"], background=t["panel"],
                              foreground=t["fg"])
        self.style.configure("TLabelframe", background=t["panel"], foreground=t["accent"])
        self.style.configure("TLabelframe.Label", background=t["panel"], foreground=t["accent"],
                              font=("Segoe UI", 10, "bold"))
        self.style.configure("TCheckbutton", background=t["bg"], foreground=t["fg"])

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.theme = THEMES[self.theme_name]
        self._apply_theme()
        self.theme_btn.configure(text="🌙 Dark" if self.theme_name == "light" else "☀️ Light")
        for fn in self._theme_callbacks:
            fn()

    # =========================================================================
    #   الشريط العلوي: العنوان + التحكم بسرعة المحاكاة + تبديل الثيم
    # =========================================================================
    def _build_top_bar(self):
        bar = ttk.Frame(self, style="Panel.TFrame")
        bar.pack(side="top", fill="x")

        title = ttk.Label(bar, text="⚡ EV Smart Charging Station Simulator",
                           style="Title.TLabel")
        title.pack(side="left", padx=16, pady=10)

        subtitle = ttk.Label(bar, text="محاكاة مفاهيم نظم التشغيل: Threads • Locks • Deadlocks • Scheduling",
                              style="Sub.TLabel")
        subtitle.pack(side="left", padx=4)

        right = ttk.Frame(bar, style="Panel.TFrame")
        right.pack(side="right", padx=16, pady=8)

        self.theme_btn = ttk.Button(right, text="☀️ Light", command=self.toggle_theme)
        self.theme_btn.pack(side="right", padx=6)

        ttk.Label(right, text="سرعة المحاكاة:", style="Panel.TLabel").pack(side="right", padx=(10, 4))
        self.speed_var = tk.DoubleVar(value=1.0)
        speed_scale = ttk.Scale(right, from_=0.2, to=5.0, variable=self.speed_var,
                                 orient="horizontal", length=160, command=self._on_speed_change)
        speed_scale.pack(side="right")
        self.speed_label = ttk.Label(right, text="1.0x", style="Panel.TLabel", width=5)
        self.speed_label.pack(side="right", padx=(4, 0))

    def _on_speed_change(self, val):
        f = float(val)
        SimSpeed.set_factor(f)
        self.speed_label.configure(text=f"{f:.1f}x")

    # =========================================================================
    #   شريط الحالة السفلي
    # =========================================================================
    def _build_status_bar(self):
        bar = ttk.Frame(self, style="Panel.TFrame")
        bar.pack(side="bottom", fill="x")
        self.status_var = tk.StringVar(value="جاهز")
        ttk.Label(bar, textvariable=self.status_var, style="Panel.TLabel").pack(
            side="left", padx=10, pady=4)
        self.cpu_var = tk.StringVar(value="CPU: --%")
        self.mem_var = tk.StringVar(value="RAM: --%")
        ttk.Label(bar, textvariable=self.mem_var, style="Panel.TLabel").pack(side="right", padx=10)
        ttk.Label(bar, textvariable=self.cpu_var, style="Panel.TLabel").pack(side="right", padx=10)

    # =========================================================================
    #   التبويبات (6 واجهات)
    # =========================================================================
    def _build_tabs(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self._theme_callbacks = []

        self.tab_dashboard = ttk.Frame(self.notebook)
        self.tab_station = ttk.Frame(self.notebook)
        self.tab_sync = ttk.Frame(self.notebook)
        self.tab_race = ttk.Frame(self.notebook)
        self.tab_deadlock = ttk.Frame(self.notebook)
        self.tab_scheduling = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_dashboard, text="📊 Dashboard")
        self.notebook.add(self.tab_station, text="🔌 Charging Station View")
        self.notebook.add(self.tab_sync, text="🔒 Synchronization Lab")
        self.notebook.add(self.tab_race, text="⚠️ Race Condition")
        self.notebook.add(self.tab_deadlock, text="🔁 Deadlock Simulation")
        self.notebook.add(self.tab_scheduling, text="🗂️ Scheduling")

        self._build_dashboard_tab()
        self._build_station_tab()
        self._build_sync_tab()
        self._build_race_tab()
        self._build_deadlock_tab()
        self._build_scheduling_tab()

    # =========================================================================
    #   1) Dashboard
    # =========================================================================
    def _build_dashboard_tab(self):
        f = self.tab_dashboard

        top = ttk.Frame(f)
        top.pack(fill="x", padx=6, pady=6)

        # كروت إحصائيات
        self.stat_cards = {}
        card_defs = [
            ("cars_total", "إجمالي السيارات", "0"),
            ("cars_charging", "قيد الشحن", "0"),
            ("cars_done", "اكتملت", "0"),
            ("energy_total", "الطاقة المسلَّمة (kWh)", "0.0"),
            ("ports_free", "منافذ حرة", f"{self.station.num_ports}"),
        ]
        for key, label, default in card_defs:
            card = ttk.Frame(top, style="Panel.TFrame", padding=12)
            card.pack(side="left", expand=True, fill="both", padx=6)
            val_lbl = ttk.Label(card, text=default, style="Panel.TLabel",
                                 font=("Segoe UI", 20, "bold"))
            val_lbl.pack()
            ttk.Label(card, text=label, style="Sub.TLabel").pack()
            self.stat_cards[key] = val_lbl

        mid = ttk.Frame(f)
        mid.pack(fill="both", expand=True, padx=6, pady=6)

        # رسم بياني: الطاقة الكلية مع الزمن
        left_panel = ttk.Frame(mid, style="Panel.TFrame", padding=8)
        left_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(left_panel, text="إجمالي الطاقة المسلَّمة عبر الزمن (kWh)",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.dash_fig = Figure(figsize=(5, 3), dpi=100)
        self.dash_ax = self.dash_fig.add_subplot(111)
        self.dash_canvas = FigureCanvasTkAgg(self.dash_fig, master=left_panel)
        self.dash_canvas.get_tk_widget().pack(fill="both", expand=True)

        # رسم بياني: موارد النظام CPU/RAM (psutil + multiprocessing)
        right_panel = ttk.Frame(mid, style="Panel.TFrame", padding=8)
        right_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(right_panel, text="موارد النظام (Process منفصل عبر psutil)",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.sys_fig = Figure(figsize=(5, 3), dpi=100)
        self.sys_ax = self.sys_fig.add_subplot(111)
        self.sys_canvas = FigureCanvasTkAgg(self.sys_fig, master=right_panel)
        self.sys_canvas.get_tk_widget().pack(fill="both", expand=True)

        # سجل أحداث مباشر
        bottom = ttk.Frame(f, style="Panel.TFrame", padding=8)
        bottom.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        ttk.Label(bottom, text="سجل الأحداث المباشر (Live Event Log)",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.dash_log = tk.Listbox(bottom, height=8, bg=self.theme["panel"],
                                    fg=self.theme["fg"], borderwidth=0,
                                    highlightthickness=0, font=("Consolas", 9))
        self.dash_log.pack(fill="both", expand=True, pady=4)

        self._theme_callbacks.append(self._refresh_dash_log_colors)
        self._redraw_dashboard_charts()

    def _refresh_dash_log_colors(self):
        self.dash_log.configure(bg=self.theme["panel"], fg=self.theme["fg"])

    def _redraw_dashboard_charts(self):
        t = self.theme
        for ax, fig, canvas in [(self.dash_ax, self.dash_fig, self.dash_canvas),
                                 (self.sys_ax, self.sys_fig, self.sys_canvas)]:
            fig.patch.set_facecolor(t["panel"])
            ax.set_facecolor(t["panel"])
            ax.tick_params(colors=t["fg"])
            for spine in ax.spines.values():
                spine.set_color(t["grid"])
            ax.title.set_color(t["fg"])
            ax.xaxis.label.set_color(t["fg"])
            ax.yaxis.label.set_color(t["fg"])

    # =========================================================================
    #   2) Charging Station View
    # =========================================================================
    def _build_station_tab(self):
        f = self.tab_station

        controls = ttk.Frame(f, style="Panel.TFrame", padding=8)
        controls.pack(fill="x", padx=6, pady=6)

        ttk.Button(controls, text="➕ إضافة سيارة عشوائية", style="Accent.TButton",
                   command=self._add_random_car).pack(side="left", padx=4)
        ttk.Button(controls, text="➕➕ إضافة 5 سيارات", command=self._add_five_cars
                   ).pack(side="left", padx=4)
        ttk.Button(controls, text="🧹 تفريغ الكل", command=self._clear_cars
                   ).pack(side="left", padx=4)

        ttk.Label(controls, text="عدد منافذ الشحن:", style="Panel.TLabel").pack(side="left", padx=(20, 4))
        self.ports_var = tk.IntVar(value=self.station.num_ports)
        ports_spin = ttk.Spinbox(controls, from_=1, to=12, textvariable=self.ports_var, width=5,
                                  command=self._on_ports_changed)
        ports_spin.pack(side="left")

        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        # منافذ الشحن (Resources) - شبكة بطاقات
        ports_panel = ttk.Frame(body, style="Panel.TFrame", padding=8)
        ports_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(ports_panel, text="منافذ الشحن (Resources)", style="Panel.TLabel",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))

        self.ports_canvas_frame = ttk.Frame(ports_panel, style="Panel.TFrame")
        self.ports_canvas_frame.pack(fill="x")
        self.port_widgets = []
        self._rebuild_port_widgets()

        # قائمة السيارات (Threads/Processes)
        cars_panel = ttk.Frame(body, style="Panel.TFrame", padding=8)
        cars_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(cars_panel, text="قائمة السيارات (Threads قيد التنفيذ)", style="Panel.TLabel",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))

        columns = ("id", "name", "battery", "energy", "state", "port", "priority")
        self.cars_tree = ttk.Treeview(cars_panel, columns=columns, show="headings", height=14)
        headers = {"id": "ID", "name": "السيارة", "battery": "البطارية %",
                   "energy": "kWh المطلوبة", "state": "الحالة", "port": "المنفذ",
                   "priority": "الأولوية"}
        for c in columns:
            self.cars_tree.heading(c, text=headers[c])
            self.cars_tree.column(c, width=100, anchor="center")
        self.cars_tree.pack(fill="both", expand=True)

    def _rebuild_port_widgets(self):
        for w in self.ports_canvas_frame.winfo_children():
            w.destroy()
        self.port_widgets = []
        cols = 3
        for i in range(self.station.num_ports):
            cell = tk.Canvas(self.ports_canvas_frame, width=140, height=90,
                             bg=self.theme["panel"], highlightthickness=1,
                             highlightbackground=self.theme["grid"])
            cell.grid(row=i // cols, column=i % cols, padx=6, pady=6)
            self.port_widgets.append(cell)
        self._redraw_ports()

    def _on_ports_changed(self):
        new_n = self.ports_var.get()
        if new_n == self.station.num_ports:
            return
        # إعادة بناء مدير الموارد بعدد منافذ جديد (آمن إذا لا توجد سيارات قيد الشحن)
        if any(s is not None for s in self.station.ports_status):
            messagebox.showwarning("تنبيه", "أوقف السيارات قيد الشحن أولاً قبل تغيير عدد المنافذ.")
            self.ports_var.set(self.station.num_ports)
            return
        self.station.num_ports = new_n
        self.station.ports_status = [None] * new_n
        self.station.port_semaphore = threading.Semaphore(new_n)
        self._rebuild_port_widgets()

    def _redraw_ports(self):
        t = self.theme
        for i, cell in enumerate(self.port_widgets):
            cell.delete("all")
            occupied = self.station.ports_status[i] is not None
            color = t["bad"] if occupied else t["good"]
            cell.create_rectangle(4, 4, 136, 86, outline=color, width=2, fill=t["panel"])
            cell.create_text(70, 25, text=f"منفذ #{i}", fill=t["accent"],
                             font=("Segoe UI", 10, "bold"))
            status_text = "مشغول 🔴" if occupied else "حر 🟢"
            cell.create_text(70, 50, text=status_text, fill=t["fg"], font=("Segoe UI", 10))
            if occupied:
                car = self.cars.get(self.station.ports_status[i])
                if car:
                    cell.create_text(70, 70, text=car.name, fill=t["subtle"],
                                     font=("Segoe UI", 8))

    # ---- إدارة السيارات ----
    def _add_random_car(self):
        car = generate_random_car(self.next_car_id)
        self.cars[car.car_id] = car
        self.next_car_id += 1

        thread = CarChargingThread(self.station, car, self.scheduler.policy,
                                    on_update=self._on_car_update,
                                    on_finish=self._on_car_finish)
        self.car_threads[car.car_id] = thread
        thread.start()
        self._refresh_cars_tree()
        self.status_var.set(f"تمت إضافة {car.name} (طاقة مطلوبة: {car.required_energy} kWh)")

    def _add_five_cars(self):
        for _ in range(5):
            self._add_random_car()
            time.sleep(0.02)

    def _clear_cars(self):
        for th in self.car_threads.values():
            th.stop()
        self.cars.clear()
        self.car_threads.clear()
        self.next_car_id = 1
        self._refresh_cars_tree()

    def _on_car_update(self, car: CarJob):
        # يُستدعى من خيط آخر -> فقط نحدّث القاموس، والرسم يتم في الخيط الرئيسي
        self.cars[car.car_id] = car

    def _on_car_finish(self, car: CarJob):
        self.event_queue.put(("FINISH", f"[{time.strftime('%H:%M:%S')}] "
                                          f"السيارة {car.name} انتهت بنجاح ✅"))

    def _refresh_cars_tree(self):
        for row in self.cars_tree.get_children():
            self.cars_tree.delete(row)
        for car in sorted(self.cars.values(), key=lambda c: c.car_id):
            port_text = str(car.assigned_port) if car.assigned_port is not None else "-"
            self.cars_tree.insert("", "end", values=(
                car.car_id, car.name, f"{car.battery_level:.1f}",
                car.required_energy, car.state.value, port_text, car.priority
            ))
        self._redraw_ports()

    # =========================================================================
    #   3) Synchronization Lab
    # =========================================================================
    def _build_sync_tab(self):
        f = self.tab_sync

        intro = ttk.Frame(f, style="Panel.TFrame", padding=10)
        intro.pack(fill="x", padx=6, pady=6)
        ttk.Label(intro, text="🔒 معمل المزامنة: Lock / Semaphore / Condition Variable",
                  style="Panel.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(intro, text="يحاكي هذا المعمل كيف تتنافس عدة خيوط (سيارات) على مورد محدود "
                              "(عدد منافذ الشحن) باستخدام Semaphore، وكيف يحمي Lock القسم "
                              "الحرج (Critical Section) عند تحديث عداد الطاقة.",
                  style="Sub.TLabel", wraplength=1100, justify="right").pack(anchor="w", pady=(4, 0))

        controls = ttk.Frame(f, style="Panel.TFrame", padding=10)
        controls.pack(fill="x", padx=6, pady=6)

        ttk.Label(controls, text="عدد الخيوط المتنافسة:", style="Panel.TLabel").pack(side="left")
        self.sync_threads_var = tk.IntVar(value=8)
        ttk.Spinbox(controls, from_=2, to=20, textvariable=self.sync_threads_var,
                    width=5).pack(side="left", padx=6)

        ttk.Button(controls, text="▶️ تشغيل تجربة Semaphore", style="Accent.TButton",
                   command=self._run_semaphore_demo).pack(side="left", padx=10)
        ttk.Button(controls, text="🔁 إعادة تعيين", command=self._reset_sync_demo
                   ).pack(side="left", padx=4)

        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        # عرض حالة الـ Semaphore
        sem_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        sem_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(sem_panel, text=f"حالة Semaphore (عدد المنافذ = {self.station.num_ports})",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.sem_canvas = tk.Canvas(sem_panel, height=120, bg=self.theme["panel"],
                                     highlightthickness=0)
        self.sem_canvas.pack(fill="x", pady=8)

        ttk.Label(sem_panel, text="سجل تنافس الخيوط على الموارد:",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 0))
        self.sync_log = tk.Listbox(sem_panel, height=12, bg=self.theme["panel"],
                                    fg=self.theme["fg"], borderwidth=0,
                                    highlightthickness=0, font=("Consolas", 9))
        self.sync_log.pack(fill="both", expand=True, pady=4)

        # شرح بصري للـ Critical Section
        cs_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        cs_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(cs_panel, text="القسم الحرج (Critical Section) محمي بـ Lock",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.cs_canvas = tk.Canvas(cs_panel, height=320, bg=self.theme["panel"],
                                    highlightthickness=0)
        self.cs_canvas.pack(fill="both", expand=True, pady=8)

        self._theme_callbacks.append(self._refresh_sync_colors)
        self._draw_semaphore_state()
        self._draw_critical_section(active=False)

    def _refresh_sync_colors(self):
        self.sem_canvas.configure(bg=self.theme["panel"])
        self.cs_canvas.configure(bg=self.theme["panel"])
        self.sync_log.configure(bg=self.theme["panel"], fg=self.theme["fg"])
        self._draw_semaphore_state()
        self._draw_critical_section(active=False)

    def _draw_semaphore_state(self, available=None):
        t = self.theme
        self.sem_canvas.delete("all")
        n = self.station.num_ports
        if available is None:
            # حساب القيمة الحالية للسيمافور بشكل تقريبي (للعرض)
            occupied = sum(1 for s in self.station.ports_status if s is not None)
            available = n - occupied
        w = self.sem_canvas.winfo_width() or 600
        slot_w = min(60, (w - 40) / max(n, 1))
        for i in range(n):
            x0 = 20 + i * (slot_w + 10)
            color = t["good"] if i < available else t["bad"]
            self.sem_canvas.create_rectangle(x0, 30, x0 + slot_w, 90, fill=color, outline="")
            self.sem_canvas.create_text(x0 + slot_w / 2, 105, text=f"{i}", fill=t["fg"])
        self.sem_canvas.create_text(w / 2, 15, text=f"المتاح: {available} / {n}",
                                     fill=t["accent"], font=("Segoe UI", 10, "bold"))

    def _draw_critical_section(self, active: bool, label: str = "خارج القسم الحرج"):
        t = self.theme
        self.cs_canvas.delete("all")
        w = self.cs_canvas.winfo_width() or 400
        h = self.cs_canvas.winfo_height() or 300
        color = t["bad"] if active else t["grid"]
        self.cs_canvas.create_rectangle(20, 20, w - 20, h - 20, outline=t["accent"],
                                         width=2, dash=(4, 2))
        self.cs_canvas.create_text(w / 2, 40, text="🔒 Critical Section (عداد الطاقة)",
                                    fill=t["accent"], font=("Segoe UI", 11, "bold"))
        cx, cy = w / 2, h / 2
        self.cs_canvas.create_oval(cx - 40, cy - 40, cx + 40, cy + 40, fill=color, outline="")
        self.cs_canvas.create_text(cx, cy, text="🔐" if active else "🔓",
                                    font=("Segoe UI", 24))
        self.cs_canvas.create_text(cx, cy + 60, text=label, fill=t["fg"],
                                    font=("Segoe UI", 10))

    def _run_semaphore_demo(self):
        n_threads = self.sync_threads_var.get()
        self.sync_log.delete(0, "end")

        def worker(idx):
            self.sync_log.insert("end", f"  خيط #{idx}: ينتظر دور للحصول على منفذ...")
            self.sync_log.see("end")
            acquired = self.station.port_semaphore.acquire(timeout=5)
            if not acquired:
                self.sync_log.insert("end", f"  خيط #{idx}: ❌ انتهت المهلة بدون مورد")
                return
            with self.station.ports_lock:
                self.sync_log.insert("end", f"  خيط #{idx}: ✅ حصل على Semaphore ودخل Critical Section")
                self.sync_log.see("end")
                self.after(0, lambda: self._draw_critical_section(True, f"خيط #{idx} يعمل الآن"))
                SimSpeed.sleep(0.6)
            self.station.port_semaphore.release()
            self.sync_log.insert("end", f"  خيط #{idx}: 🔓 حرر Semaphore وخرج")
            self.sync_log.see("end")
            self.after(0, lambda: self._draw_semaphore_state())
            self.after(0, lambda: self._draw_critical_section(False))

        self.sync_log.insert("end", f"🚀 بدء {n_threads} خيط يتنافسون على "
                                     f"{self.station.num_ports} منافذ (Semaphore)...")
        for i in range(n_threads):
            threading.Thread(target=worker, args=(i,), daemon=True).start()
            time.sleep(0.05)

    def _reset_sync_demo(self):
        self.sync_log.delete(0, "end")
        self._draw_semaphore_state()
        self._draw_critical_section(False)

    # =========================================================================
    #   4) Race Condition Demonstration
    # =========================================================================
    def _build_race_tab(self):
        f = self.tab_race

        intro = ttk.Frame(f, style="Panel.TFrame", padding=10)
        intro.pack(fill="x", padx=6, pady=6)
        ttk.Label(intro, text="⚠️ توضيح Race Condition على عداد الطاقة المشترك",
                  style="Panel.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(intro,
                  text="كل خيط يمثل سيارة تضيف 1.0 kWh إلى عداد طاقة مشترك. في الحالة "
                       "(بدون قفل) قد تتداخل القراءة/الكتابة بين الخيوط فتُفقد بعض "
                       "الزيادات (Lost Update). في الحالة (مع قفل) تتم الحماية عبر "
                       "threading.Lock فتكون النتيجة دائماً صحيحة.",
                  style="Sub.TLabel", wraplength=1100, justify="right").pack(anchor="w", pady=(4, 0))

        controls = ttk.Frame(f, style="Panel.TFrame", padding=10)
        controls.pack(fill="x", padx=6, pady=6)

        ttk.Label(controls, text="عدد الخيوط:", style="Panel.TLabel").pack(side="left")
        self.race_threads_var = tk.IntVar(value=50)
        ttk.Spinbox(controls, from_=5, to=500, increment=5,
                    textvariable=self.race_threads_var, width=6).pack(side="left", padx=6)

        ttk.Button(controls, text="▶️ تشغيل التجربة (بدون قفل وبقفل)", style="Accent.TButton",
                   command=self._run_race_demo).pack(side="left", padx=10)
        ttk.Button(controls, text="🔁 إعادة تعيين", command=self._reset_race_demo
                   ).pack(side="left", padx=4)

        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        unsafe_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        unsafe_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(unsafe_panel, text="❌ بدون مزامنة (Race Condition)",
                  style="Panel.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.unsafe_result = ttk.Label(unsafe_panel, text="القيمة الفعلية: -- / المتوقعة: --",
                                        style="Panel.TLabel", font=("Segoe UI", 14, "bold"))
        self.unsafe_result.pack(anchor="w", pady=10)
        self.unsafe_bar = tk.Canvas(unsafe_panel, height=40, bg=self.theme["panel"],
                                     highlightthickness=0)
        self.unsafe_bar.pack(fill="x")

        safe_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        safe_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(safe_panel, text="✅ مع Lock (Synchronized)",
                  style="Panel.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.safe_result = ttk.Label(safe_panel, text="القيمة الفعلية: -- / المتوقعة: --",
                                      style="Panel.TLabel", font=("Segoe UI", 14, "bold"))
        self.safe_result.pack(anchor="w", pady=10)
        self.safe_bar = tk.Canvas(safe_panel, height=40, bg=self.theme["panel"],
                                   highlightthickness=0)
        self.safe_bar.pack(fill="x")

        self._theme_callbacks.append(self._refresh_race_colors)

    def _refresh_race_colors(self):
        for c in (self.unsafe_bar, self.safe_bar):
            c.configure(bg=self.theme["panel"])

    def _run_race_demo(self):
        n = self.race_threads_var.get()
        self.station.reset_counters()
        self.unsafe_result.configure(text="جارٍ التشغيل...")
        self.safe_result.configure(text="جارٍ التشغيل...")

        def run_unsafe():
            threads = []
            for _ in range(n):
                th = threading.Thread(target=self.station.unsafe_increment, args=(1.0,))
                threads.append(th)
                th.start()
            for th in threads:
                th.join()
            actual = self.station.shared_energy_counter
            self.after(0, lambda: self._show_race_result(False, actual, n))

        def run_safe():
            threads = []
            for _ in range(n):
                th = threading.Thread(target=self.station.safe_increment, args=(1.0,))
                threads.append(th)
                th.start()
            for th in threads:
                th.join()
            actual = self.station.protected_energy_counter
            self.after(0, lambda: self._show_race_result(True, actual, n))

        threading.Thread(target=run_unsafe, daemon=True).start()
        threading.Thread(target=run_safe, daemon=True).start()

    def _show_race_result(self, safe: bool, actual: float, expected: int):
        t = self.theme
        lbl = self.safe_result if safe else self.unsafe_result
        bar = self.safe_bar if safe else self.unsafe_bar
        correct = abs(actual - expected) < 1e-9
        color = t["good"] if (safe or correct) else t["bad"]
        lbl.configure(text=f"القيمة الفعلية: {actual:.1f} / المتوقعة: {expected}"
                            + ("  ✅" if correct else "  ❌ (فقدان تحديثات!)"))
        bar.delete("all")
        w = bar.winfo_width() or 400
        ratio = min(1.0, actual / expected) if expected else 0
        bar.create_rectangle(0, 0, w, 40, fill=t["grid"], outline="")
        bar.create_rectangle(0, 0, w * ratio, 40, fill=color, outline="")
        bar.create_text(w / 2, 20, text=f"{ratio*100:.1f}%", fill=t["fg"])

    def _reset_race_demo(self):
        self.station.reset_counters()
        self.unsafe_result.configure(text="القيمة الفعلية: -- / المتوقعة: --")
        self.safe_result.configure(text="القيمة الفعلية: -- / المتوقعة: --")
        for c in (self.unsafe_bar, self.safe_bar):
            c.delete("all")

    # =========================================================================
    #   5) Deadlock Simulation
    # =========================================================================
    def _build_deadlock_tab(self):
        f = self.tab_deadlock

        intro = ttk.Frame(f, style="Panel.TFrame", padding=10)
        intro.pack(fill="x", padx=6, pady=6)
        ttk.Label(intro, text="🔁 محاكاة الجمود (Deadlock) بين عمليتي [الدفع] و [البطارية]",
                  style="Panel.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(intro,
                  text="السيناريو: عملية A تقفل [نظام الدفع] ثم تطلب [نظام البطارية]، "
                       "بينما عملية B تقفل [نظام البطارية] ثم تطلب [نظام الدفع] في نفس "
                       "اللحظة تقريباً => حلقة انتظار دائرية (Circular Wait) = Deadlock. "
                       "الحل: فرض ترتيب موحّد لطلب الأقفال.",
                  style="Sub.TLabel", wraplength=1100, justify="right").pack(anchor="w", pady=(4, 0))

        controls = ttk.Frame(f, style="Panel.TFrame", padding=10)
        controls.pack(fill="x", padx=6, pady=6)

        ttk.Button(controls, text="💥 تشغيل سيناريو Deadlock", style="Accent.TButton",
                   command=lambda: self._run_deadlock_demo(safe=False)).pack(side="left", padx=4)
        ttk.Button(controls, text="✅ تشغيل النسخة الآمنة (بدون Deadlock)",
                   command=lambda: self._run_deadlock_demo(safe=True)).pack(side="left", padx=4)
        ttk.Button(controls, text="🔁 إعادة تعيين", command=self._reset_deadlock_demo
                   ).pack(side="left", padx=4)

        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        graph_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        graph_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(graph_panel, text="مخطط انتظار الموارد (Resource Allocation Graph)",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.deadlock_canvas = tk.Canvas(graph_panel, height=320, bg=self.theme["panel"],
                                          highlightthickness=0)
        self.deadlock_canvas.pack(fill="both", expand=True, pady=8)

        log_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        log_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(log_panel, text="سجل تتابع الأقفال (Lock Sequence Log)",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.deadlock_log = tk.Listbox(log_panel, height=16, bg=self.theme["panel"],
                                        fg=self.theme["fg"], borderwidth=0,
                                        highlightthickness=0, font=("Consolas", 9))
        self.deadlock_log.pack(fill="both", expand=True, pady=4)

        self.deadlock_state = {"a_holder": None, "b_holder": None,
                                "a_waiter": None, "b_waiter": None}

        self._theme_callbacks.append(self._refresh_deadlock_colors)
        self._draw_deadlock_graph()

    def _refresh_deadlock_colors(self):
        self.deadlock_canvas.configure(bg=self.theme["panel"])
        self.deadlock_log.configure(bg=self.theme["panel"], fg=self.theme["fg"])
        self._draw_deadlock_graph()

    def _draw_deadlock_graph(self):
        t = self.theme
        c = self.deadlock_canvas
        c.delete("all")
        w = c.winfo_width() or 500
        h = c.winfo_height() or 320

        # عقد: عملية A, عملية B, مورد الدفع, مورد البطارية
        pa = (w * 0.2, h * 0.25)
        pb = (w * 0.2, h * 0.75)
        ra = (w * 0.75, h * 0.25)
        rb = (w * 0.75, h * 0.75)

        st = self.deadlock_state

        def node(pos, label, shape="oval"):
            x, y = pos
            r = 35
            if shape == "oval":
                c.create_oval(x - r, y - r, x + r, y + r, outline=t["accent"], width=2,
                              fill=t["panel"])
            else:
                c.create_rectangle(x - r, y - r, x + r, y + r, outline=t["accent"], width=2,
                                   fill=t["panel"])
            c.create_text(x, y, text=label, fill=t["fg"], font=("Segoe UI", 9, "bold"))

        def arrow(p1, p2, color, dashed=False):
            c.create_line(*p1, *p2, fill=color, width=2, arrow="last",
                          dash=(4, 2) if dashed else None)

        node(pa, "عملية A\n(الدفع→البطارية)")
        node(pb, "عملية B\n(البطارية→الدفع)")
        node(ra, "🔒 مورد الدفع", shape="rect")
        node(rb, "🔒 مورد البطارية", shape="rect")

        # خطوط الحيازة (Held By) و الانتظار (Waiting For)
        if st["a_holder"] == "A":
            arrow(ra, pa, t["good"])  # resource -> process (held)
        if st["b_holder"] == "B":
            arrow(rb, pb, t["good"])
        if st["a_waiter"] == "A":
            arrow(pa, rb, t["bad"], dashed=True)  # process -> resource (waiting)
        if st["b_waiter"] == "B":
            arrow(pb, ra, t["bad"], dashed=True)

        if st["a_waiter"] == "A" and st["b_waiter"] == "B" and \
           st["a_holder"] == "A" and st["b_holder"] == "B":
            c.create_text(w / 2, h / 2, text="⚠️ DEADLOCK\nCircular Wait!",
                          fill=t["bad"], font=("Segoe UI", 14, "bold"))

    def _log_deadlock(self, msg):
        self.deadlock_log.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}")
        self.deadlock_log.see("end")

    def _run_deadlock_demo(self, safe: bool):
        self.deadlock_log.delete(0, "end")
        st = self.deadlock_state
        st.update({"a_holder": None, "b_holder": None, "a_waiter": None, "b_waiter": None})
        self._draw_deadlock_graph()

        def log_cb(msg):
            self.event_queue.put(("LOCK", msg))
            # تحديث تقريبي لحالة الرسم بالاعتماد على نص الرسالة
            if "تم قفل [نظام الدفع]" in msg:
                proc = "A" if msg.startswith("A") else "B"
                if proc == "A":
                    st["a_holder"] = "A"
            if "تم قفل [نظام البطارية]" in msg:
                proc = "A" if msg.startswith("A") else "B"
                if proc == "B":
                    st["b_holder"] = "B"
                elif proc == "A" and not safe:
                    st["a_holder"] = "A"
            if "محاولة قفل [نظام البطارية]" in msg and msg.startswith("A"):
                st["a_waiter"] = "A"
            if "محاولة قفل [نظام الدفع]" in msg and msg.startswith("B"):
                st["b_waiter"] = "B"
            self.after(0, self._draw_deadlock_graph)

        if safe:
            self.event_queue.put(("LOCK", "🟢 تشغيل النسخة الآمنة: كل العمليات تطلب "
                                            "[الدفع] ثم [البطارية] بنفس الترتيب"))
            threading.Thread(target=self.station.process_safe_ordered,
                            args=("A", 0.8, log_cb), daemon=True).start()
            threading.Thread(target=self.station.process_safe_ordered,
                            args=("B", 0.8, log_cb), daemon=True).start()
        else:
            self.event_queue.put(("LOCK", "🔴 تشغيل سيناريو Deadlock: ترتيب أقفال متعارض!"))
            threading.Thread(target=self.station.process_payment_then_battery,
                            args=("A", 1.0, log_cb), daemon=True).start()
            threading.Thread(target=self.station.process_battery_then_payment,
                            args=("B", 1.0, log_cb), daemon=True).start()

            def detector():
                SimSpeed.sleep(2.5)
                if self.station.lock_a.locked() and self.station.lock_b.locked():
                    self.event_queue.put(("LOCK", "🚨 تم رصد Deadlock: كل عملية تنتظر "
                                                    "مورداً يملكه الطرف الآخر!"))
            threading.Thread(target=detector, daemon=True).start()

    def _reset_deadlock_demo(self):
        self.deadlock_log.delete(0, "end")
        self.deadlock_state = {"a_holder": None, "b_holder": None,
                                "a_waiter": None, "b_waiter": None}
        self._draw_deadlock_graph()
        # ملاحظة: إن كانت الأقفال محتجزة من سيناريو سابق (deadlock حقيقي)
        # فهذا طبيعي ويُحاكي ضرورة إعادة تشغيل النظام (Process Restart)
        if self.station.lock_a.locked() or self.station.lock_b.locked():
            self.station.lock_a = threading.Lock()
            self.station.lock_b = threading.Lock()
            self._log_deadlock("♻️ تم 'إعادة تشغيل' الأقفال (محاكاة إعادة تشغيل النظام)")

    # =========================================================================
    #   6) Scheduling Visualizer
    # =========================================================================
    def _build_scheduling_tab(self):
        f = self.tab_scheduling

        intro = ttk.Frame(f, style="Panel.TFrame", padding=10)
        intro.pack(fill="x", padx=6, pady=6)
        ttk.Label(intro, text="🗂️ جدولة طلبات الشحن (Charging Job Scheduling)",
                  style="Panel.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(intro,
                  text="تُمثَّل كل سيارة كمهمة (Job) لها زمن وصول، زمن خدمة تقديري "
                       "(Burst Time)، وأولوية. اختر سياسة الجدولة لرؤية كيف يُعاد "
                       "ترتيب قائمة الانتظار وكيف يتغير زمن الانتظار لكل سيارة.",
                  style="Sub.TLabel", wraplength=1100, justify="right").pack(anchor="w", pady=(4, 0))

        controls = ttk.Frame(f, style="Panel.TFrame", padding=10)
        controls.pack(fill="x", padx=6, pady=6)

        ttk.Label(controls, text="سياسة الجدولة:", style="Panel.TLabel").pack(side="left")
        self.policy_var = tk.StringVar(value=SchedulingPolicy.FCFS.value)
        policy_combo = ttk.Combobox(controls, textvariable=self.policy_var, state="readonly",
                                     values=[p.value for p in SchedulingPolicy], width=28)
        policy_combo.pack(side="left", padx=6)
        policy_combo.bind("<<ComboboxSelected>>", self._on_policy_change)

        ttk.Label(controls, text="Time Quantum (لـ RR):", style="Panel.TLabel").pack(side="left", padx=(20, 4))
        self.quantum_var = tk.DoubleVar(value=1.5)
        ttk.Spinbox(controls, from_=0.5, to=5.0, increment=0.5,
                    textvariable=self.quantum_var, width=5).pack(side="left")

        ttk.Button(controls, text="🔄 إعادة ترتيب القائمة الحالية", style="Accent.TButton",
                   command=self._reorder_schedule).pack(side="left", padx=10)

        body = ttk.Frame(f)
        body.pack(fill="both", expand=True, padx=6, pady=6)

        # جدول المهام بعد الجدولة
        table_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        table_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ttk.Label(table_panel, text="قائمة الانتظار بعد الجدولة",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        columns = ("order", "name", "arrival", "burst", "priority", "waiting")
        self.sched_tree = ttk.Treeview(table_panel, columns=columns, show="headings", height=14)
        headers = {"order": "الترتيب", "name": "السيارة", "arrival": "وقت الوصول",
                   "burst": "Burst Time", "priority": "الأولوية", "waiting": "زمن الانتظار"}
        for c in columns:
            self.sched_tree.heading(c, text=headers[c])
            self.sched_tree.column(c, width=110, anchor="center")
        self.sched_tree.pack(fill="both", expand=True)

        # مخطط Gantt
        gantt_panel = ttk.Frame(body, style="Panel.TFrame", padding=10)
        gantt_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        ttk.Label(gantt_panel, text="مخطط جانت (Gantt Chart) التقديري",
                  style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.gantt_fig = Figure(figsize=(5, 4), dpi=100)
        self.gantt_ax = self.gantt_fig.add_subplot(111)
        self.gantt_canvas = FigureCanvasTkAgg(self.gantt_fig, master=gantt_panel)
        self.gantt_canvas.get_tk_widget().pack(fill="both", expand=True)

        self._theme_callbacks.append(self._reorder_schedule)
        self._reorder_schedule()

    def _on_policy_change(self, event=None):
        for p in SchedulingPolicy:
            if p.value == self.policy_var.get():
                self.scheduler.policy = p
                break
        self._reorder_schedule()

    def _reorder_schedule(self):
        self.scheduler.time_quantum = self.quantum_var.get()
        jobs = [c for c in self.cars.values() if c.state != CarState.DONE]
        ordered = self.scheduler.order_jobs(jobs)

        for row in self.sched_tree.get_children():
            self.sched_tree.delete(row)

        # حساب زمن الانتظار التقديري التراكمي
        cum_time = 0.0
        gantt_data = []
        for idx, car in enumerate(ordered):
            wait = round(cum_time, 2)
            self.sched_tree.insert("", "end", values=(
                idx + 1, car.name, f"{car.arrival_time % 1000:.1f}",
                car.burst_time, car.priority, wait
            ))
            if self.scheduler.policy == SchedulingPolicy.ROUND_ROBIN:
                remaining = car.burst_time
                t0 = cum_time
                while remaining > 0:
                    slice_t = min(self.scheduler.time_quantum, remaining)
                    gantt_data.append((car.name, t0, slice_t))
                    t0 += slice_t
                    remaining -= slice_t
                cum_time = t0
            else:
                gantt_data.append((car.name, cum_time, car.burst_time))
                cum_time += car.burst_time

        self._draw_gantt(gantt_data)

    def _draw_gantt(self, gantt_data):
        t = self.theme
        ax = self.gantt_ax
        ax.clear()
        self.gantt_fig.patch.set_facecolor(t["panel"])
        ax.set_facecolor(t["panel"])

        colors = [t["accent"], t["good"], t["warn"], t["bad"], t["subtle"]]
        for i, (name, start, dur) in enumerate(gantt_data):
            ax.barh(name, dur, left=start, color=colors[i % len(colors)], edgecolor=t["bg"])

        ax.set_xlabel("الزمن (ثوانٍ تقديرية)", color=t["fg"])
        ax.set_title(f"سياسة: {self.scheduler.policy.value}", color=t["fg"])
        ax.tick_params(colors=t["fg"])
        for spine in ax.spines.values():
            spine.set_color(t["grid"])
        self.gantt_fig.tight_layout()
        self.gantt_canvas.draw_idle()

    # =========================================================================
    #   حلقات التحديث الدورية
    # =========================================================================
    def _poll_events(self):
        """يسحب الأحداث من event_queue ويعرضها في سجل الـ Dashboard"""
        try:
            while True:
                category, msg = self.event_queue.get_nowait()
                self.dash_log.insert("end", f"[{category}] {msg}")
                self.dash_log.see("end")
                if self.dash_log.size() > 200:
                    self.dash_log.delete(0, 10)
        except queue.Empty:
            pass

        self._refresh_cars_tree()
        self._update_stat_cards()
        self.after(200, self._poll_events)

    def _poll_system_monitor(self):
        """يسحب بيانات CPU/RAM من العملية المنفصلة (multiprocessing.Queue)"""
        try:
            while True:
                ts, cpu, mem = self.mp_queue.get_nowait()
                self.cpu_history.append(cpu)
                self.mem_history.append(mem)
                if len(self.cpu_history) > 60:
                    self.cpu_history.pop(0)
                    self.mem_history.pop(0)
                self.cpu_var.set(f"CPU: {cpu:.1f}%")
                self.mem_var.set(f"RAM: {mem:.1f}%")
        except queue.Empty:
            pass
        self.after(500, self._poll_system_monitor)

    def _update_stat_cards(self):
        total = len(self.cars)
        charging = sum(1 for c in self.cars.values() if c.state == CarState.CHARGING)
        done = sum(1 for c in self.cars.values() if c.state == CarState.DONE)
        free_ports = sum(1 for s in self.station.ports_status if s is None)

        self.stat_cards["cars_total"].configure(text=str(total))
        self.stat_cards["cars_charging"].configure(text=str(charging))
        self.stat_cards["cars_done"].configure(text=str(done))
        self.stat_cards["energy_total"].configure(text=f"{self.station.total_energy_delivered:.1f}")
        self.stat_cards["ports_free"].configure(text=f"{free_ports}/{self.station.num_ports}")

    def _update_charts(self):
        t = self.theme
        now = time.strftime("%H:%M:%S")
        self.time_history.append(now)
        self.energy_history.append(self.station.total_energy_delivered)
        if len(self.energy_history) > 30:
            self.energy_history.pop(0)
            self.time_history.pop(0)

        # رسم الطاقة عبر الزمن
        ax = self.dash_ax
        ax.clear()
        ax.plot(range(len(self.energy_history)), self.energy_history,
                color=t["accent"], linewidth=2, marker="o", markersize=3)
        ax.fill_between(range(len(self.energy_history)), self.energy_history,
                        color=t["accent"], alpha=0.15)
        ax.set_title("الطاقة الكلية (kWh)", color=t["fg"])
        ax.tick_params(colors=t["fg"], labelbottom=False)
        self.dash_fig.patch.set_facecolor(t["panel"])
        ax.set_facecolor(t["panel"])
        for spine in ax.spines.values():
            spine.set_color(t["grid"])
        self.dash_fig.tight_layout()
        self.dash_canvas.draw_idle()

        # رسم CPU/RAM
        ax2 = self.sys_ax
        ax2.clear()
        ax2.plot(self.cpu_history, color=t["warn"], label="CPU %", linewidth=2)
        ax2.plot(self.mem_history, color=t["good"], label="RAM %", linewidth=2)
        ax2.set_ylim(0, 100)
        ax2.set_title("استخدام CPU / RAM", color=t["fg"])
        ax2.tick_params(colors=t["fg"], labelbottom=False)
        ax2.legend(facecolor=t["panel"], labelcolor=t["fg"], fontsize=8)
        self.sys_fig.patch.set_facecolor(t["panel"])
        ax2.set_facecolor(t["panel"])
        for spine in ax2.spines.values():
            spine.set_color(t["grid"])
        self.sys_fig.tight_layout()
        self.sys_canvas.draw_idle()

        self.after(1000, self._update_charts)

    # =========================================================================
    #   الإغلاق
    # =========================================================================
    def _on_close(self):
        self.mp_stop.set()
        for th in self.car_threads.values():
            th.stop()
        if self.monitor_proc.is_alive():
            self.monitor_proc.terminate()
        self.destroy()


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    app = EVChargingApp()
    app.mainloop()
