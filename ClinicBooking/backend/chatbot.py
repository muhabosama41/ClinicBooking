"""Rule-based chatbot: predefined questions and answers, in English and Arabic.

Answers use live data from the database (doctors, hours, services, the patient's own bookings).
Matching is keyword based - no external AI service is involved.
"""
import re
from datetime import date, datetime

import loyalty
import notify
from config import POINT_VALUE_EGP, POINTS_PER_VISIT, VISIT_MINUTES, WEEKDAYS

ARABIC = re.compile(r"[؀-ۿ]")
_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})


def normalize(text: str) -> str:
    t = text.lower().translate(_AR_MAP)
    t = re.sub(r"[ً-ْـ]", "", t)        # Arabic diacritics + tatweel
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ------------------------------------------------------------------ intents
# intent id -> keywords (English + Arabic). The intent with the most matching text wins.
_RAW = {
    "greeting": [],
    "booking_how": ["how to book", "how do i book", "how can i book", "make an appointment", "book an appointment",
                    "book a visit", "book appointment", "booking steps", "ازاي احجز", "كيف احجز", "طريقه الحجز",
                    "احجز موعد", "حجز موعد", "اعمل حجز", "احجز كشف"],
    "cancel_how": ["cancel", "cancellation", "الغي", "الغاء", "الغيه", "كنسل"],
    "change_how": ["change", "reschedule", "modify", "postpone", "another time", "edit my", "اغير", "تغيير",
                   "عدل", "تعديل", "تاجيل", "اجل الحجز"],
    "doctors_list": ["which doctors", "what doctors", "who are the doctors", "list of doctors", "available doctors",
                     "doctors available", "our doctors", "doctors", "مين الدكاتره", "الدكاتره الموجودين",
                     "الدكاتره", "الاطباء", "دكاتره"],
    "specialties": ["specialty", "specialties", "speciality", "specialization", "specialist", "تخصص", "تخصصات",
                    "اخصائي"],
    "hours": ["working hours", "work hours", "opening hours", "schedule", "availability", "working times",
              "when do the doctors", "hours", "مواعيد عمل الدكاتره", "مواعيد عمل", "مواعيد الدكاتره",
              "ساعات العمل", "بيشتغلو", "بيشتغل", "مواعيد الدكتور"],
    "services_list": ["services", "what do you offer", "treatments", "الخدمات", "خدمات", "الخدمه"],
    "services_price": ["services price", "service price", "services cost", "services fees", "price of", "prices of", "service cost", "how much",
                       "prices", "price", "cost", "fees", "fee", "سعر الخدمات", "اسعار الخدمات", "اسعار",
                       "سعر", "بكام", "تكلفه", "كام"],
    "appointments_view": ["my appointments", "my bookings", "see my bookings", "view my bookings",
                          "see my appointments", "view my appointments", "show my appointments",
                          "اشوف حجوزاتي", "شوف حجوزاتي", "حجوزاتي", "مواعيدي"],
    "status": ["booking status", "appointment status", "status", "is my booking", "accepted", "approved",
               "confirmed", "pending", "حاله الحجز", "حاله حجزي", "حاله", "اتقبل", "موافقه", "تاكيد الحجز"],
    "next_appt": ["next appointment", "next visit", "upcoming", "my next", "when is my", "موعدي القادم",
                  "موعدي الجاي", "القادم", "الجاي", "امتي موعدي", "امتي حجزي", "ميعادي"],
    "coupons": ["coupon", "promo code", "promo", "voucher", "discount code", "discount", "كوبون", "كود الخصم",
                "كود", "خصم", "قسيمه"],
    "points_how": ["loyalty", "points", "reward", "rewards", "نقاط الولاء", "نقاط", "نقطه"],
    "my_points": ["my points", "points balance", "how many points", "my balance", "نقاطي", "رصيد النقاط",
                  "رصيدي", "كام نقطه"],
}
INTENTS = {k: [normalize(w) for w in v] for k, v in _RAW.items()}
GREETINGS = {"hi", "hello", "hey", "hola", "مرحبا", "اهلا", "هلا", "السلام", "صباح", "مساء", "ازيك"}
THANKS = {"thanks", "thank", "thx", "شكرا", "تسلم", "متشكر"}


def _hit(text, tokens, kw):
    if len(kw) <= 3 and " " not in kw:        # very short words must match a whole word
        return kw in tokens
    return kw in text


def detect(message: str):
    text = normalize(message)
    tokens = set(text.split())
    if tokens & THANKS:
        return "thanks"
    best, best_score = None, 0
    for intent, kws in INTENTS.items():
        score = sum(len(k) for k in kws if _hit(text, tokens, k))
        if score > best_score:
            best, best_score = intent, score
    if best_score >= 4:
        return best
    if tokens & GREETINGS or text.startswith("السلام"):
        return "greeting"
    return "fallback"


# --------------------------------------------------------------------- menu
MENU = [
    {"en": "Booking assistance", "ar": "مساعدة في الحجز", "items": [
        ("booking_how", "How do I book an appointment?", "إزاي أحجز موعد؟"),
        ("cancel_how", "How do I cancel a booking?", "إزاي ألغي الحجز؟"),
        ("change_how", "How do I change my appointment time?", "إزاي أغيّر ميعاد الحجز؟")]},
    {"en": "Doctor information", "ar": "معلومات الدكاترة", "items": [
        ("doctors_list", "Which doctors are available?", "مين الدكاترة الموجودين؟"),
        ("specialties", "What is each doctor's specialty?", "إيه تخصص كل دكتور؟"),
        ("hours", "What are the doctors' working hours?", "مواعيد عمل الدكاترة؟")]},
    {"en": "Clinic services", "ar": "خدمات العيادة", "items": [
        ("services_list", "What services are available?", "إيه الخدمات المتاحة؟"),
        ("services_price", "How much do the services cost?", "أسعار الخدمات؟"),
        ("specialties", "Is there a specific specialty?", "هل فيه تخصص معين؟")]},
    {"en": "My appointments", "ar": "حجوزاتي", "items": [
        ("appointments_view", "How do I see my bookings?", "أشوف حجوزاتي إزاي؟"),
        ("status", "How do I know my booking status?", "أعرف حالة الحجز إزاي؟"),
        ("next_appt", "When is my next appointment?", "إمتى موعدي القادم؟")]},
    {"en": "Coupons & points", "ar": "الكوبونات والنقاط", "items": [
        ("coupons", "How do I use a coupon?", "إزاي أستخدم كوبون خصم؟"),
        ("points_how", "How do loyalty points work?", "نقاط الولاء بتشتغل إزاي؟"),
        ("my_points", "How many points do I have?", "عندي كام نقطة؟")]},
]
LABELS = {i: {"en": en, "ar": ar} for c in MENU for i, en, ar in c["items"]}


def menu(lang):
    return {
        "title": "Clinic assistant" if lang == "en" else "مساعد العيادة",
        "hello": ("Hi! I can help with bookings, doctors, services and your appointments. Pick a topic or type a question."
                  if lang == "en" else
                  "أهلًا! أقدر أساعدك في الحجز ومعلومات الدكاترة والخدمات ومواعيدك. اختار موضوع أو اكتب سؤالك."),
        "back": "Menu" if lang == "en" else "القائمة",
        "placeholder": "Type your question…" if lang == "en" else "اكتب سؤالك…",
        "send": "Send" if lang == "en" else "إرسال",
        "categories": [{"title": c[lang], "items": [{"intent": i, "label": {"en": en, "ar": ar}[lang]}
                                                    for i, en, ar in c["items"]]} for c in MENU],
    }


# ------------------------------------------------------------------ answers
AR_DAYS = {"Sunday": "الأحد", "Monday": "الإثنين", "Tuesday": "الثلاثاء", "Wednesday": "الأربعاء",
           "Thursday": "الخميس", "Friday": "الجمعة", "Saturday": "السبت"}
AR_STATUS = {"pending": "في انتظار موافقة العيادة", "accepted": "تم القبول", "confirmed": "تم التأكيد",
             "rejected": "مرفوض", "cancelled": "ملغي", "completed": "تمت الزيارة"}
EN_STATUS = {"pending": "waiting for clinic approval", "accepted": "accepted", "confirmed": "confirmed",
             "rejected": "rejected", "cancelled": "cancelled", "completed": "completed"}


def _money(v, lang):
    v = float(v)
    n = f"{v:,.0f}" if v == int(v) else f"{v:,.2f}"
    return f"{n} EGP" if lang == "en" else f"{n} جنيه"


def _day(d, lang):
    return d if lang == "en" else AR_DAYS.get(d, d)


def _when(a, lang):
    try:
        dt = datetime.strptime(a["date"], "%Y-%m-%d")
    except ValueError:
        return f"{a['date']} {a['time']}"
    if lang == "en":
        return f"{dt.strftime('%a, %d %b %Y')} at {a['time']}"
    return f"{AR_DAYS[dt.strftime('%A')]} {dt.strftime('%d-%m-%Y')} الساعة {a['time']}"


def _doctors(db):
    return db.execute("""SELECT d.id, u.name, s.name AS specialty, d.fee FROM doctors d
                         JOIN users u ON u.id=d.user_id JOIN specialties s ON s.id=d.specialty_id
                         ORDER BY u.name""").fetchall()


def _hours_text(blocks, lang):
    """Group days that share the same hours: 'Sunday, Monday: 10:00–14:00'."""
    groups = {}
    for b in sorted(blocks, key=lambda b: (WEEKDAYS.index(b["day"]), b["start_time"])):
        groups.setdefault((b["start_time"], b["end_time"]), []).append(_day(b["day"], lang))
    sep = ", " if lang == "en" else "، "
    return " | ".join(f"{sep.join(days)}: {s}–{e}" for (s, e), days in groups.items())


def answer(db, user_id: int, intent: str, lang: str) -> str:
    en = lang == "en"
    if intent in ("greeting", "thanks", "fallback"):
        return {
            "greeting": ("Hello! How can I help you today? Pick a topic below or type your question.",
                         "أهلًا بيك! أقدر أساعدك في إيه النهارده؟ اختار موضوع من تحت أو اكتب سؤالك."),
            "thanks": ("You're welcome! Ask me anything else about your visit.",
                       "العفو! اسألني في أي حاجة تانية عن زيارتك."),
            "fallback": ("Sorry, I didn't understand that. I can answer questions about booking, doctors, services, "
                         "your appointments, coupons and points. Try one of the topics below.",
                         "آسف، مفهمتش سؤالك. أقدر أجاوب عن الحجز والدكاترة والخدمات وحجوزاتك والكوبونات والنقاط. "
                         "جرّب واحد من المواضيع اللي تحت."),
        }[intent][0 if en else 1]

    if intent == "booking_how":
        return (("Booking takes four steps:\n"
                 "1. Open “Find a doctor” and press “Book a visit” next to the doctor you want.\n"
                 f"2. Pick a date, then one of the free times (each visit lasts {VISIT_MINUTES} minutes).\n"
                 "3. Optionally tick any services, enter a coupon code or use your loyalty points.\n"
                 "4. Press “Request this appointment”. The clinic reviews it and you get a notification with the decision.")
                if en else
                ("الحجز بيتم في 4 خطوات:\n"
                 "1. افتح «Find a doctor» واضغط «Book a visit» جنب الدكتور اللي عايزه.\n"
                 f"2. اختار التاريخ وبعدين واحد من المواعيد الفاضية (مدة الكشف {VISIT_MINUTES} دقيقة).\n"
                 "3. لو عايز، علّم على خدمة أو أكتر، واكتب كود خصم أو استخدم نقاطك.\n"
                 "4. اضغط «Request this appointment». العيادة بتراجع الطلب وهيجيلك إشعار بالقرار."))

    if intent == "cancel_how":
        return (("Open “My appointments” and press “Cancel” next to a booking that is pending or accepted. "
                 "Points you used on that booking go back to your balance.") if en else
                "افتح «My appointments» واضغط «Cancel» جنب الحجز (طالما لسه في الانتظار أو متقبّل). "
                "النقاط اللي استخدمتها في الحجز بترجعلك تاني.")

    if intent == "change_how":
        return (("A booking can't be edited directly. To change the time, cancel it from “My appointments” and book a new "
                 "time with the same doctor. Your points are returned when you cancel.") if en else
                "الحجز مش بيتعدل مباشرة. عشان تغيّر الميعاد، الغي الحجز من «My appointments» واحجز ميعاد جديد "
                "مع نفس الدكتور. نقاطك بترجعلك لما تلغي.")

    if intent == "doctors_list":
        docs = _doctors(db)
        if not docs:
            return "No doctors are listed yet." if en else "مفيش دكاترة مسجلين لسه."
        lines = [f"• {d['name']} — {d['specialty']} ({_money(d['fee'], lang)})" for d in docs]
        return (("Our doctors (with the visit fee):\n" if en else "الدكاترة الموجودين (مع سعر الكشف):\n") + "\n".join(lines))

    if intent == "specialties":
        specs = db.execute("SELECT * FROM specialties ORDER BY name").fetchall()
        lines = []
        for s in specs:
            names = [r["name"] for r in db.execute("""SELECT u.name FROM doctors d JOIN users u ON u.id=d.user_id
                                                      WHERE d.specialty_id=? ORDER BY u.name""", (s["id"],))]
            lines.append(f"• {s['name']}: " + (", ".join(names) if names else ("no doctor yet" if en else "مفيش دكتور لسه")))
        return (("Specialties and their doctors:\n" if en else "التخصصات والدكاترة بتوعها:\n") + "\n".join(lines) +
                ("\nUse the specialty buttons on “Find a doctor” to filter." if en else
                 "\nتقدر تفلتر بالتخصص من صفحة «Find a doctor»."))

    if intent == "hours":
        lines = []
        for d in _doctors(db):
            blocks = db.execute("SELECT * FROM schedules WHERE doctor_id=?", (d["id"],)).fetchall()
            lines.append(f"• {d['name']}: " + (_hours_text(blocks, lang) if blocks else ("no hours set yet" if en else "لسه مفيش مواعيد")))
        if not lines:
            return "No doctors are listed yet." if en else "مفيش دكاترة مسجلين لسه."
        return (("Doctors' working hours:\n" if en else "مواعيد عمل الدكاترة:\n") + "\n".join(lines) +
                (f"\nEach visit lasts {VISIT_MINUTES} minutes; free times appear when you pick a date." if en else
                 f"\nمدة الكشف {VISIT_MINUTES} دقيقة، والمواعيد الفاضية بتظهر لما تختار التاريخ."))

    if intent in ("services_list", "services_price"):
        specs = db.execute("""SELECT sp.name AS spec, s.name, s.price FROM services s
                              JOIN specialties sp ON sp.id=s.specialty_id WHERE s.is_active=1
                              ORDER BY sp.name, s.price""").fetchall()
        if not specs:
            return "No services are available right now." if en else "مفيش خدمات متاحة دلوقتي."
        groups = {}
        for r in specs:
            groups.setdefault(r["spec"], []).append(r)
        lines = []
        for spec, items in groups.items():
            if intent == "services_price":
                lines.append(f"{spec}:\n" + "\n".join(f"   – {i['name']} — {_money(i['price'], lang)}" for i in items))
            else:
                lines.append(f"{spec}: " + ", ".join(i["name"] for i in items))
        head = {("services_list", True): "Optional services by specialty (you can add several to one booking):\n",
                ("services_list", False): "الخدمات الاختيارية حسب التخصص (تقدر تضيف أكتر من خدمة في الحجز):\n",
                ("services_price", True): "Service prices (each service is charged separately from the visit fee):\n",
                ("services_price", False): "أسعار الخدمات (كل خدمة بتتحاسب لوحدها غير سعر الكشف):\n"}[(intent, en)]
        tail = ("" if intent == "services_price" else
                ("\nAsk “How much do the services cost?” for prices." if en else "\nاسأل «أسعار الخدمات؟» لو عايز الأسعار."))
        return head + "\n".join("• " + l for l in lines) + tail

    if intent == "appointments_view":
        n = db.execute("SELECT COUNT(*) FROM appointments WHERE patient_id=?", (user_id,)).fetchone()[0]
        return ((f"Open “My appointments” in the menu to see all your bookings, their status and what each one costs. "
                 f"Press “Details” for the full breakdown. You currently have {n} booking(s).") if en else
                (f"افتح «My appointments» من القائمة وهتشوف كل حجوزاتك وحالتها وتكلفة كل حجز. "
                 f"اضغط «Details» للتفاصيل الكاملة. عندك دلوقتي {n} حجز."))

    if intent == "status":
        rows = db.execute("""SELECT a.date, a.time, a.status, u.name AS doctor FROM appointments a
                             JOIN doctors d ON d.id=a.doctor_id JOIN users u ON u.id=d.user_id
                             WHERE a.patient_id=? ORDER BY a.date DESC, a.time DESC LIMIT 5""", (user_id,)).fetchall()
        names = EN_STATUS if en else AR_STATUS
        intro = ("The status is shown next to each booking in “My appointments”. Pending means the clinic hasn't "
                 "decided yet; you'll get a notification when it does.\n") if en else \
                ("الحالة بتظهر جنب كل حجز في «My appointments». «في انتظار الموافقة» معناها العيادة لسه مقرّرتش، "
                 "وهيجيلك إشعار أول ما تقرر.\n")
        if not rows:
            return intro + ("You have no bookings yet." if en else "معندكش حجوزات لسه.")
        lines = [f"• {r['doctor']} — {_when(r, lang)}: {names.get(r['status'], r['status'])}" for r in rows]
        return intro + ("Your latest bookings:\n" if en else "آخر حجوزاتك:\n") + "\n".join(lines)

    if intent == "next_appt":
        nxt = notify.upcoming(db, user_id, limit=1)
        if not nxt:
            return ("You have no upcoming appointments. Use “Find a doctor” to book one." if en else
                    "معندكش مواعيد جاية. من «Find a doctor» تقدر تحجز ميعاد.")
        a = nxt[0]
        return ((f"Your next appointment is with {a['doctor']} ({a['specialty']}) on {_when(a, lang)} "
                 f"— {EN_STATUS.get(a['status'], a['status'])}.") if en else
                (f"موعدك الجاي مع {a['doctor']} ({a['specialty']}) يوم {_when(a, lang)} "
                 f"— {AR_STATUS.get(a['status'], a['status'])}."))

    if intent == "coupons":
        return (("Have a coupon code? Type it in the “Coupon” box on the booking page and press Apply. The code must be "
                 "active, not expired and not used up. The percentage comes off your visit fee plus services.") if en else
                ("معاك كود خصم؟ اكتبه في خانة «Coupon» في صفحة الحجز واضغط Apply. الكود لازم يكون شغّال ومنتهاش "
                 "ومتخلصش مرات استخدامه. نسبة الخصم بتتحسب على سعر الكشف + الخدمات."))

    if intent == "points_how":
        return ((f"You earn {POINTS_PER_VISIT} loyalty points for every completed visit. Each point is worth "
                 f"{_money(POINT_VALUE_EGP, 'en')} off. On the booking page tick “Use my points” to apply them. "
                 "See your balance and history under “Loyalty points”.") if en else
                (f"بتكسب {POINTS_PER_VISIT} نقطة ولاء مع كل زيارة بتتم. النقطة الواحدة بخصم "
                 f"{_money(POINT_VALUE_EGP, 'ar')}. في صفحة الحجز علّم على «Use my points» عشان تستخدمها. "
                 "رصيدك وسجل نقاطك في صفحة «Loyalty points»."))

    if intent == "my_points":
        b = loyalty.balance(db, user_id)
        return ((f"You have {b} points, worth {_money(b * POINT_VALUE_EGP, 'en')} off your next booking.") if en else
                (f"رصيدك {b} نقطة، قيمتها {_money(b * POINT_VALUE_EGP, 'ar')} خصم على حجزك الجاي."))

    return answer(db, user_id, "fallback", lang)


def reply(db, user_id, message="", intent=None, lang="en"):
    """Return (answer text, language used)."""
    if message and ARABIC.search(message):
        lang = "ar"
    if lang not in ("en", "ar"):
        lang = "en"
    if not intent or (intent not in INTENTS and intent not in ("thanks", "fallback")):
        intent = detect(message or "")
    return answer(db, user_id, intent, lang), lang
