# ⚡ EV Smart Charging Station Simulator
### مشروع جامعي - محاكاة مفاهيم نظم التشغيل عبر محطة شحن سيارات كهربائية ذكية

## التشغيل
```bash
pip install matplotlib psutil
python3 main.py
```
يتطلب Python مع `tkinter` (مُضمّن في أغلب توزيعات Python الرسمية لـ Windows/macOS؛
على Linux: `sudo apt install python3-tk`).

## بنية المشروع
```
ev_sim/
├── main.py              # الواجهة الرئيسية (tkinter) - 6 تبويبات
├── core/
│   └── simulation.py    # محرك المحاكاة: Threads, Locks, Semaphores, Scheduler, DB
└── station.db           # تُنشأ تلقائياً (sqlite3) لتخزين السجلات
```

## التبويبات الستة وما تمثله من مفاهيم نظم التشغيل

| التبويب | المفهوم | الأدوات المستخدمة |
|---|---|---|
| 📊 Dashboard | إحصائيات عامة + مراقبة موارد النظام عبر عملية مستقلة | `multiprocessing`, `psutil`, `matplotlib`, `queue` |
| 🔌 Charging Station View | Processes/Threads + Resource Allocation | `threading`, `Semaphore`, `Lock` |
| 🔒 Synchronization Lab | Semaphore + Critical Section + Lock | `threading.Semaphore`, `threading.Lock` |
| ⚠️ Race Condition | Lost Update مقارنة بدون/مع قفل | `threading.Lock` |
| 🔁 Deadlock Simulation | Circular Wait بين قفلين + الحل بالترتيب الموحد | `threading.Lock` ×2 |
| 🗂️ Scheduling | FCFS / SJF / Round Robin / Priority + Gantt Chart | خوارزميات جدولة + `matplotlib` |

## ميزات إضافية
- 🎛️ **التحكم بسرعة المحاكاة**: شريط تمرير في الأعلى يضبط `SimSpeed.factor` (0.2x – 5x)
  ويؤثر على جميع عمليات `time.sleep` في المحاكاة.
- 🌗 **Dark / Light Mode**: زر تبديل في الأعلى يطبّق ثيمين كاملين على كل الواجهات والرسوم.
- 🗄️ **sqlite3**: يسجل كل عملية شحن وكل حدث في `station.db` لإمكانية التحليل اللاحق.
- 📈 **matplotlib مدمج (FigureCanvasTkAgg)**: رسوم بيانية حية للطاقة، CPU/RAM، ومخطط Gantt.

## ملاحظات للعرض التقديمي (Demo)
1. ابدأ من **Charging Station View** وأضف عدة سيارات لرؤية التزاحم على المنافذ (Resources).
2. انتقل إلى **Synchronization Lab** وشغّل تجربة Semaphore لرؤية القسم الحرج بصرياً.
3. في **Race Condition**، شغّل التجربة بعدد خيوط كبير (مثلاً 200) لرؤية فرق واضح
   بين النتيجة الفعلية والمتوقعة في الحالة "بدون قفل".
4. في **Deadlock Simulation**، شغّل السيناريو الخطر أولاً لرؤية الجمود، ثم شغّل
   النسخة الآمنة لمقارنة السلوك.
5. في **Scheduling**، بدّل بين السياسات (FCFS/SJF/RR/Priority) وراقب تغيّر مخطط جانت
   وأزمنة الانتظار.
