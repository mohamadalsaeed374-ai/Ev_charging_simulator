"""
core/simulation.py
====================
المحرك الأساسي لمحاكاة محطة شحن سيارات كهربائية ذكية.
يحاكي مفاهيم نظم التشغيل:
- Processes / Threads  -> سيارات كهربائية + شواحن (Charger Threads)
- Resources             -> منافذ الشحن (Charging Ports) كموارد محدودة
- Synchronization       -> Lock / RLock / Semaphore / Condition
- Race Conditions       -> عداد طاقة مشترك بدون/مع قفل
- Deadlocks             -> قفلين متبادلين بين عمليتي شحن وصيانة
- Scheduling            -> FCFS / SJF / Round Robin / Priority لجدولة طلبات الشحن
"""

import threading
import multiprocessing
import queue
import time
import random
import sqlite3
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Optional


# ---------------------------------------------------------------------------
#  إعدادات عامة قابلة للتعديل من الواجهة (سرعة المحاكاة)
# ---------------------------------------------------------------------------
class SimSpeed:
    """
    عامل سرعة عام يتحكم بسرعة كل العمليات (Time Dilation).
    1.0 = سرعة طبيعية, 2.0 = ضِعف السرعة, 0.5 = نصف السرعة (أبطأ)
    """
    factor = 1.0
    _lock = threading.Lock()

    @classmethod
    def set_factor(cls, f: float):
        with cls._lock:
            cls.factor = max(0.1, min(f, 10.0))

    @classmethod
    def sleep(cls, base_seconds: float):
        """نوم متوافق مع سرعة المحاكاة الحالية"""
        with cls._lock:
            f = cls.factor
        time.sleep(base_seconds / f)


# ---------------------------------------------------------------------------
#  حالات السيارة وأنواع الجدولة
# ---------------------------------------------------------------------------
class CarState(Enum):
    WAITING = "في الانتظار"
    CHARGING = "قيد الشحن"
    DONE = "اكتمل الشحن"
    BLOCKED = "محظور (Deadlock)"


class SchedulingPolicy(Enum):
    FCFS = "FCFS - أول جاء أول خدم"
    SJF = "SJF - أقصر مهمة أولاً"
    ROUND_ROBIN = "Round Robin"
    PRIORITY = "Priority Scheduling"


# ---------------------------------------------------------------------------
#  نموذج بيانات السيارة (تمثل Process/Job في نظام التشغيل)
# ---------------------------------------------------------------------------
@dataclass
class CarJob:
    car_id: int
    name: str
    battery_level: float          # نسبة الشحن الحالية 0-100
    required_energy: float        # كمية الطاقة المطلوبة (kWh)
    priority: int = 1             # 1 = الأعلى أولوية
    arrival_time: float = field(default_factory=time.time)
    state: CarState = CarState.WAITING
    assigned_port: Optional[int] = None
    burst_time: float = 0.0       # الزمن التقديري للشحن (لـ SJF)
    waiting_time: float = 0.0
    finished_time: Optional[float] = None

    def __post_init__(self):
        # زمن الخدمة التقديري يتناسب مع الطاقة المطلوبة
        self.burst_time = round(self.required_energy / 10.0, 2) + 0.5


# ---------------------------------------------------------------------------
#  قاعدة البيانات (sqlite3) لتخزين سجلات الشحن والإحصائيات
# ---------------------------------------------------------------------------
class StationDB:
    def __init__(self, path: str = "station.db"):
        self.path = path
        self._local = threading.local()
        self._init_db()

    def _conn(self):
        if not hasattr(self._local, "conn"):
            self._local.conn = sqlite3.connect(self.path, check_same_thread=False)
        return self._local.conn

    def _init_db(self):
        conn = sqlite3.connect(self.path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS charging_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                car_id INTEGER,
                car_name TEXT,
                port_id INTEGER,
                energy_kwh REAL,
                start_time REAL,
                end_time REAL,
                policy TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL,
                category TEXT,
                message TEXT
            )
        """)
        conn.commit()
        conn.close()

    def log_charge(self, car: CarJob, policy: str):
        conn = self._conn()
        conn.execute(
            "INSERT INTO charging_log (car_id, car_name, port_id, energy_kwh, "
            "start_time, end_time, policy) VALUES (?,?,?,?,?,?,?)",
            (car.car_id, car.name, car.assigned_port, car.required_energy,
             car.arrival_time, car.finished_time, policy)
        )
        conn.commit()

    def log_event(self, category: str, message: str):
        conn = self._conn()
        conn.execute(
            "INSERT INTO events_log (ts, category, message) VALUES (?,?,?)",
            (time.time(), category, message)
        )
        conn.commit()

    def fetch_summary(self):
        conn = self._conn()
        cur = conn.execute("SELECT COUNT(*), COALESCE(SUM(energy_kwh),0) FROM charging_log")
        return cur.fetchone()

    def fetch_recent_events(self, limit=50):
        conn = self._conn()
        cur = conn.execute(
            "SELECT ts, category, message FROM events_log ORDER BY id DESC LIMIT ?",
            (limit,)
        )
        return cur.fetchall()


# ---------------------------------------------------------------------------
#  محطة الشحن - الموارد المشتركة (Charging Ports) والمزامنة
# ---------------------------------------------------------------------------
class ChargingStation:
    """
    تمثل المحطة كمدير موارد (Resource Manager) بعدد منافذ شحن محدود.
    - self.port_semaphore : Semaphore يحدد عدد السيارات التي يمكن أن تُشحن بالتوازي
    - self.ports_lock     : Lock لحماية قائمة حالة المنافذ (Critical Section)
    - self.shared_energy_counter : عداد مشترك يُستخدم لتجربة Race Condition
    """

    def __init__(self, num_ports: int = 4, db: Optional[StationDB] = None,
                 event_queue: Optional["queue.Queue"] = None):
        self.num_ports = num_ports
        self.ports_status = [None] * num_ports   # None = حر, وإلا car_id
        self.ports_lock = threading.Lock()
        self.port_semaphore = threading.Semaphore(num_ports)
        self.condition = threading.Condition(self.ports_lock)

        # ---- لمحاكاة Race Condition ----
        self.shared_energy_counter = 0.0          # بدون حماية
        self.protected_energy_counter = 0.0       # بمحاكاة قفل
        self.counter_lock = threading.Lock()

        # ---- لمحاكاة Deadlock ----
        self.lock_a = threading.Lock()  # مثال: قفل "نظام الدفع"
        self.lock_b = threading.Lock()  # مثال: قفل "نظام البطارية"

        self.db = db or StationDB()
        self.event_queue = event_queue or queue.Queue()

        self.running = True
        self.stats_lock = threading.Lock()
        self.total_energy_delivered = 0.0
        self.completed_cars = 0

    # ----------------------------------------------------------------
    def log(self, category: str, message: str):
        ts = time.strftime("%H:%M:%S")
        full_msg = f"[{ts}] {message}"
        self.event_queue.put((category, full_msg))
        self.db.log_event(category, message)

    # ----------------------------------------------------------------
    def acquire_port(self, car: CarJob, timeout: Optional[float] = None) -> Optional[int]:
        """يحجز منفذ شحن حر (Resource Allocation) باستخدام Semaphore + Lock"""
        acquired = self.port_semaphore.acquire(timeout=timeout)
        if not acquired:
            return None
        with self.ports_lock:
            for i, status in enumerate(self.ports_status):
                if status is None:
                    self.ports_status[i] = car.car_id
                    car.assigned_port = i
                    self.log("PORT", f"السيارة {car.name} حجزت المنفذ #{i}")
                    return i
        # في حالة نادرة لم يجد منفذاً (تزامن) -> أعد السيمافور
        self.port_semaphore.release()
        return None

    def release_port(self, car: CarJob):
        with self.ports_lock:
            if car.assigned_port is not None:
                self.ports_status[car.assigned_port] = None
                self.log("PORT", f"السيارة {car.name} حررت المنفذ #{car.assigned_port}")
                car.assigned_port = None
        self.port_semaphore.release()

    # ----------------------------------------------------------------
    #   Race Condition Demo
    # ----------------------------------------------------------------
    def unsafe_increment(self, amount: float):
        """تحديث غير محمي - يوضح Race Condition"""
        temp = self.shared_energy_counter
        SimSpeed.sleep(0.001)  # محاكاة تأخير بين القراءة والكتابة
        self.shared_energy_counter = temp + amount

    def safe_increment(self, amount: float):
        """تحديث محمي بقفل - الحل الصحيح"""
        with self.counter_lock:
            temp = self.protected_energy_counter
            SimSpeed.sleep(0.001)
            self.protected_energy_counter = temp + amount

    def reset_counters(self):
        self.shared_energy_counter = 0.0
        self.protected_energy_counter = 0.0

    # ----------------------------------------------------------------
    #   Deadlock Demo
    # ----------------------------------------------------------------
    def process_payment_then_battery(self, name: str, hold_time: float,
                                      log_cb=None):
        """يحاول قفل (الدفع) ثم (البطارية) - ترتيب A -> B"""
        if log_cb: log_cb(f"{name}: محاولة قفل [نظام الدفع]")
        with self.lock_a:
            if log_cb: log_cb(f"{name}: تم قفل [نظام الدفع] ✅")
            SimSpeed.sleep(hold_time)
            if log_cb: log_cb(f"{name}: محاولة قفل [نظام البطارية]")
            with self.lock_b:
                if log_cb: log_cb(f"{name}: تم قفل [نظام البطارية] ✅ - اكتملت العملية")
                SimSpeed.sleep(0.2)

    def process_battery_then_payment(self, name: str, hold_time: float,
                                      log_cb=None):
        """يحاول قفل (البطارية) ثم (الدفع) - ترتيب B -> A => تعارض = Deadlock"""
        if log_cb: log_cb(f"{name}: محاولة قفل [نظام البطارية]")
        with self.lock_b:
            if log_cb: log_cb(f"{name}: تم قفل [نظام البطارية] ✅")
            SimSpeed.sleep(hold_time)
            if log_cb: log_cb(f"{name}: محاولة قفل [نظام الدفع]")
            with self.lock_a:
                if log_cb: log_cb(f"{name}: تم قفل [نظام الدفع] ✅ - اكتملت العملية")
                SimSpeed.sleep(0.2)

    def process_safe_ordered(self, name: str, hold_time: float, log_cb=None):
        """الحل الآمن: كل الخيوط تطلب الأقفال بنفس الترتيب (A ثم B) لتجنب Deadlock"""
        if log_cb: log_cb(f"{name}: محاولة قفل [نظام الدفع] (ترتيب موحّد)")
        with self.lock_a:
            if log_cb: log_cb(f"{name}: تم قفل [نظام الدفع] ✅")
            SimSpeed.sleep(hold_time)
            if log_cb: log_cb(f"{name}: محاولة قفل [نظام البطارية]")
            with self.lock_b:
                if log_cb: log_cb(f"{name}: تم قفل [نظام البطارية] ✅ - اكتملت العملية بأمان")
                SimSpeed.sleep(0.2)


# ---------------------------------------------------------------------------
#  مُجدول طلبات الشحن (Scheduler) - يحاكي خوارزميات جدولة CPU
# ---------------------------------------------------------------------------
class ChargingScheduler:
    """
    يطبّق سياسات جدولة مختلفة على قائمة من CarJob قبل تمريرها للتنفيذ.
    """

    def __init__(self, policy: SchedulingPolicy = SchedulingPolicy.FCFS,
                 time_quantum: float = 1.5):
        self.policy = policy
        self.time_quantum = time_quantum

    def order_jobs(self, jobs: List[CarJob]) -> List[CarJob]:
        jobs = list(jobs)
        if self.policy == SchedulingPolicy.FCFS:
            return sorted(jobs, key=lambda j: j.arrival_time)
        elif self.policy == SchedulingPolicy.SJF:
            return sorted(jobs, key=lambda j: j.burst_time)
        elif self.policy == SchedulingPolicy.PRIORITY:
            return sorted(jobs, key=lambda j: (j.priority, j.arrival_time))
        elif self.policy == SchedulingPolicy.ROUND_ROBIN:
            # في Round Robin سيتم تقسيم burst_time عبر الـ time_quantum
            return sorted(jobs, key=lambda j: j.arrival_time)
        return jobs


# ---------------------------------------------------------------------------
#  خيط محاكاة سيارة (تمثل عملية Process/Thread يتم جدولتها)
# ---------------------------------------------------------------------------
class CarChargingThread(threading.Thread):
    """
    خيط مستقل لكل سيارة، يحاول حجز منفذ شحن (مورد) ثم يشحن تدريجياً.
    يحاكي: Thread -> Resource Request -> Critical Section -> Release
    """

    def __init__(self, station: ChargingStation, car: CarJob,
                 policy: SchedulingPolicy, on_update=None, on_finish=None):
        super().__init__(daemon=True)
        self.station = station
        self.car = car
        self.policy = policy
        self.on_update = on_update
        self.on_finish = on_finish
        self._stop_flag = threading.Event()

    def stop(self):
        self._stop_flag.set()

    def run(self):
        car = self.car
        start_wait = time.time()
        self.station.log("SCHED", f"السيارة {car.name} دخلت قائمة الانتظار "
                                    f"(سياسة: {self.policy.value})")

        timeout = 15.0
        port = self.station.acquire_port(car, timeout=timeout)
        car.waiting_time = round(time.time() - start_wait, 2)

        if port is None:
            car.state = CarState.BLOCKED
            self.station.log("SCHED", f"السيارة {car.name} لم تجد منفذاً متاحاً (انتهت المهلة)")
            if self.on_update:
                self.on_update(car)
            return

        car.state = CarState.CHARGING
        if self.on_update:
            self.on_update(car)
        self.station.log("CHARGE", f"بدأت السيارة {car.name} الشحن على المنفذ #{port}")

        # محاكاة الشحن التدريجي - مع دعم Round Robin (تبديل بالـ quantum)
        remaining = car.required_energy
        step = max(1.0, car.required_energy / 10)

        while remaining > 0 and not self._stop_flag.is_set():
            charge_amount = min(step, remaining)
            SimSpeed.sleep(0.3)  # وحدة زمن أساسية للمحاكاة
            with self.station.stats_lock:
                self.station.total_energy_delivered += charge_amount
            remaining -= charge_amount
            car.battery_level = min(100.0, car.battery_level +
                                     (charge_amount / car.required_energy) * 100)
            if self.on_update:
                self.on_update(car)

        car.state = CarState.DONE
        car.finished_time = time.time()
        with self.station.stats_lock:
            self.station.completed_cars += 1

        self.station.db.log_charge(car, self.policy.value)
        self.station.log("CHARGE", f"اكتمل شحن السيارة {car.name} "
                                    f"({car.required_energy} kWh)")
        self.station.release_port(car)
        if self.on_update:
            self.on_update(car)
        if self.on_finish:
            self.on_finish(car)


# ---------------------------------------------------------------------------
#  مولّد سيارات عشوائية
# ---------------------------------------------------------------------------
CAR_NAMES = ["Tesla M3", "Nissan Leaf", "BMW i4", "Hyundai Ioniq", "Kia EV6",
             "Chevy Bolt", "Audi e-tron", "VW ID.4", "Ford Mach-E", "Rivian R1T"]


def generate_random_car(car_id: int) -> CarJob:
    return CarJob(
        car_id=car_id,
        name=f"{random.choice(CAR_NAMES)} #{car_id}",
        battery_level=random.uniform(5, 40),
        required_energy=round(random.uniform(10, 60), 1),
        priority=random.randint(1, 3),
    )


# ---------------------------------------------------------------------------
#  واجهة Multiprocessing: مراقبة موارد النظام في عملية منفصلة (psutil)
# ---------------------------------------------------------------------------
def system_monitor_process(out_queue: multiprocessing.Queue, stop_event):
    """
    عملية منفصلة (Process) تراقب استخدام CPU/RAM للنظام بالكامل
    وترسل القيم عبر Queue إلى العملية الرئيسية - تحاكي IPC.
    """
    import psutil
    while not stop_event.is_set():
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory().percent
        try:
            out_queue.put_nowait((time.time(), cpu, mem))
        except Exception:
            pass
