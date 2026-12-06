# -*- coding: utf-8 -*-
"""
الشات بوت: بيجمع الخطوات كلها
    1) preprocessing  2) استخراج الكيانات  3) تصنيف نوع السؤال  4) الإجابة من الجداول أو الـ FAQ

الإجابة دايماً بتيجي من البيانات نفسها، فالبوت مش بيألّف معلومات.
"""
from datetime import datetime
from pathlib import Path

from .data import load_data, DEPARTMENTS, DAYS, doctor_without_title
from .entities import EntityExtractor
from .faq_search import FAQSearch
from .intent_classifier import IntentClassifier
from .preprocessing import normalize

ROOT = Path(__file__).resolve().parent.parent
NOT_FOUND = "معنديش إجابة أكيدة على السؤال ده. جرّب تسأله بشكل تاني، أو اسأل شؤون الطلاب (الدور الأول)."
HELP = ("أهلاً بيك! أنا مساعد الكلية. تقدر تسألني عن:\n"
        "- جدولك: اكتب \"انا\" واسمك، وبعدين \"جدولي النهارده\"\n"
        "- المواد: مين الدكتور، الميعاد، المكان\n"
        "- الدكاترة: بيدرّسوا إيه وامتى\n"
        "- الأماكن: فين شؤون الطلاب، الدور التالت فيه إيه\n"
        "- القاعات الفاضية: فيه قاعة فاضية يوم الثلاثاء الساعة 11\n"
        "- أسئلة عامة: التسجيل، الساعات المعتمدة، الأنشطة الطلابية")
FLOOR_NAMES = {"1": "الأول", "2": "الثاني", "3": "الثالث", "4": "الرابع"}

# كل نوع سؤال محتاج إيه علشان نقدر نجاوبه
NEEDS = {
    "student_info": lambda e, s: e["student"] or e["student_candidates"] or (e["about_me"] and s.get("student")),
    "student_schedule": lambda e, s: e["student"] or e["student_candidates"] or e["about_me"] or s.get("student"),
    "course_doctor": lambda e, s: e["courses"],
    "course_time": lambda e, s: e["courses"],
    "course_place": lambda e, s: e["courses"],
    "course_desc": lambda e, s: e["courses"],
    "doctor_courses": lambda e, s: e["doctors"],
    "place_info": lambda e, s: e["places"],
    "floor_info": lambda e, s: e["floor"],
    "free_rooms": lambda e, s: e["free"],
}


def time_text(hhmm):
    """'15:00' -> '3:00 م'"""
    h, m = map(int, hhmm.split(":"))
    return f"{h - 12 if h > 12 else h}:{m:02d} {'ص' if h < 12 else 'م'}"


def minutes(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def dept_text(code):
    return f"{DEPARTMENTS[code]} ({code})"


class ChatBot:
    def __init__(self, data_file=ROOT / "college_data.xlsx", model_file=ROOT / "models" / "intent_model.pkl"):
        self.data = load_data(data_file)
        self.extractor = EntityExtractor(self.data)
        self.classifier = IntentClassifier.load(model_file)
        self.faq_search = FAQSearch(self.data["faq"])

    # ================================================================
    def answer(self, message, session=None, now=None):
        """
        message: سؤال المستخدم
        session: dict بيفتكر بيانات المحادثة (اسم الطالب) - لكل مستخدم session لوحده
        يرجّع: {"answer": ..., "intent": ..., "confidence": ...}
        """
        session = session if session is not None else {}
        now = now or datetime.now()
        ent = self.extractor.extract(message, now)
        intent, confidence = self.choose_intent(ent, session)
        handler = getattr(self, intent)
        return {"answer": handler(ent, session, now), "intent": intent, "confidence": round(float(confidence), 2)}

    def choose_intent(self, ent, session):
        ranked = self.classifier.predict(ent["masked"])
        # ناخد أعلى نوع سؤال من أول 3 عندنا البيانات اللي محتاجها
        intent, p = "faq", 0.0
        for name, prob in ranked[:3]:
            if name not in NEEDS or NEEDS[name](ent, session):
                intent, p = name, prob
                break
        found_entities = ent["courses"] or ent["doctors"] or ent["student_candidates"] or ent["places"]
        # المصنّف مش متأكد والسؤال مفيهوش أي اسم نعرفه -> نجرب الأسئلة العامة (ولو مفيش هنقول مش عارف)
        if p < 0.4 and not found_entities:
            intent, p = "faq", dict(ranked).get("faq", 0.0)
        # السؤال تقريباً موجود حرفياً في الأسئلة العامة والمصنّف مش متأكد
        if intent != "faq" and p < 0.7 and self.faq_search.search(ent["text"])[1] >= FAQSearch.SURE_SCORE:
            intent, p = "faq", dict(ranked).get("faq", 0.0)
        return intent, p

    # ================================================================ أدوات
    def get_student(self, ent, session):
        """يرجّع (صف الطالب, رسالة لو فيه مشكلة)."""
        students = self.data["students"]
        if ent["student"]:
            session["student"] = ent["student"]  # البوت يفتكر الطالب للأسئلة الجاية
        elif ent["student_candidates"]:
            names = "\n".join(f"- {n}" for n in ent["student_candidates"][:8])
            return None, f"فيه أكتر من طالب بالاسم ده، اكتب الاسم كامل:\n{names}"
        if not session.get("student"):
            return None, "اكتب اسمك الثلاثي أو الرباعي الأول، مثلاً: انا محمد أحمد علي"
        return students[students["student_name"] == session["student"]].iloc[0], None

    def filter_group(self, rows, group):
        """المادة اللي ليها رقم مجموعة ("حزم تطبيقات مج 4") تخص المجموعة دي بس."""
        if not group:
            return rows
        return rows[(rows["group"] == "") | (rows["group"] == str(group))]

    def lines(self, rows, show_course=True, show_dept=False):
        rows = rows.assign(_d=rows["day"].map(DAYS.index)).sort_values(["_d", "start"])
        out = []
        for _, r in rows.iterrows():
            parts = []
            if show_course:
                parts.append(r["course"] + (" (سكشن)" if r["type"] == "سكشن" else ""))
            if r["group"]:
                parts.append(f"مجموعة {r['group']}")
            if show_dept:
                parts.append(f"{r['department']} سنة {r['year']}")
            parts.append(f"{r['day']} من {time_text(r['start'])} لـ {time_text(r['end'])}")
            parts.append(f"في {r['room']}")
            if r["doctor"]:
                parts.append(f"مع {r['doctor']}")
            out.append("- " + " — ".join(parts))
        return "\n".join(out)

    def course_rows(self, ent, session):
        sch = self.data["schedule"]
        rows = sch[sch["course"].isin(ent["courses"])]
        dept, year, group = ent["dept"], ent["year"], ent["group"]
        if not dept and not year and session.get("student"):  # استخدم شعبة وسنة الطالب
            st = self.data["students"]
            st = st[st["student_name"] == session["student"]].iloc[0]
            mine = rows[(rows["department"] == st["department"]) & (rows["year"] == st["year"])]
            if len(mine):
                rows, group = mine, group or st["group"]
        if dept and len(rows[rows["department"] == dept]):
            rows = rows[rows["department"] == dept]
        if year and len(rows[rows["year"] == year]):
            rows = rows[rows["year"] == year]
        if group and len(rows[rows["group"] == str(group)]):
            rows = rows[rows["group"] == str(group)]
        return rows

    # ================================================================ أنواع الأسئلة
    def greeting(self, ent, session, now):
        if any(w in ent["text"] for w in ("شكرا", "متشكر", "تسلم", "thanks")):
            return "العفو! لو محتاج أي حاجة تانية اسألني."
        return HELP

    def faq(self, ent, session, now):
        answer, score, _ = self.faq_search.search(ent["text"])
        return answer if score >= FAQSearch.MIN_SCORE else NOT_FOUND

    def student_info(self, ent, session, now):
        st, problem = self.get_student(ent, session)
        if problem:
            return problem
        group = f"المجموعة {st['group']}" if st["group"] else "ومفيش مجموعة مسجلة"
        return f"{st['student_name']}: الفرقة {st['year']}، شعبة {dept_text(st['department'])}، {group}."

    def student_schedule(self, ent, session, now):
        st, problem = self.get_student(ent, session)
        if problem:
            return problem
        sch = self.data["schedule"]
        rows = sch[(sch["department"] == st["department"]) & (sch["year"] == st["year"])]
        rows = self.filter_group(rows, st["group"])
        title = f"جدول {st['student_name']} ({st['department']} سنة {st['year']})"

        if ent["day"]:
            today = rows[rows["day"] == ent["day"]]
            if ent["minutes"] is not None:  # "المحاضرة الجاية" / "دلوقتي"
                col = "start" if ent["next"] else "end"
                today = today[today[col].map(minutes) > ent["minutes"]]
                if today.empty:  # خلصت محاضرات النهارده: نعرض أقرب يوم بعده
                    for k in range(1, 7):
                        day = DAYS[(DAYS.index(ent["day"]) + k) % 7]
                        if len(rows[rows["day"] == day]):
                            return f"{title}:\nمفيش محاضرات تانية النهارده. أقرب محاضرات يوم {day}:\n" + \
                                   self.lines(rows[rows["day"] == day])
            if today.empty:
                return f"{title}:\nمفيش محاضرات يوم {ent['day']}."
            return f"{title} - يوم {ent['day']}:\n" + self.lines(today)
        return f"{title}:\n" + self.lines(rows)

    def course_doctor(self, ent, session, now):
        rows = self.course_rows(ent, session)
        out = []
        for (course, dept, year), g in rows.groupby(["course", "department", "year"]):
            doctor = g.iloc[0]["doctor"] or "اسم مدرس هذا المقرر غير موضح في الجدول المتاح"
            out.append(f"- {course} ({dept} سنة {year}): {doctor}")
        return "\n".join(out) or NOT_FOUND

    def course_time(self, ent, session, now):
        rows = self.course_rows(ent, session)
        return self.lines(rows, show_dept=rows[["department", "year"]].drop_duplicates().shape[0] > 1) or NOT_FOUND

    def course_place(self, ent, session, now):
        rows = self.course_rows(ent, session)
        text = self.lines(rows, show_dept=rows[["department", "year"]].drop_duplicates().shape[0] > 1)
        rooms = self.data["rooms"]
        floors = []
        for room in sorted({r for rs in rows["rooms"] for r in rs}):
            f = rooms[rooms["place"] == room]
            if len(f):
                floors.append(f"{room} في الدور {FLOOR_NAMES.get(f.iloc[0]['floor'], f.iloc[0]['floor'])}")
        return (text + "\n" + "، ".join(floors)) if text else NOT_FOUND

    def course_desc(self, ent, session, now):
        c = self.data["courses"]
        out = [f"{r['course']}: {r['description']}" for _, r in c[c["course"].isin(ent["courses"])].iterrows()]
        return "\n".join(out) or "معنديش نبذة عن المادة دي."

    def doctor_courses(self, ent, session, now):
        sch = self.data["schedule"]
        wanted = {normalize(d) for d in ent["doctors"]}
        rows = sch[sch["doctors"].map(lambda ds: any(normalize(doctor_without_title(d)) in wanted for d in ds))]
        if ent["day"]:
            rows = rows[rows["day"] == ent["day"]]
        if rows.empty:
            return f"مفيش محاضرات لـ {'، '.join(ent['doctors'])}" + (f" يوم {ent['day']}." if ent["day"] else ".")
        return f"محاضرات {'، '.join(ent['doctors'])}:\n" + self.lines(rows, show_dept=True)

    def place_info(self, ent, session, now):
        rooms = self.data["rooms"]
        out = []
        for place in ent["places"]:
            r = rooms[rooms["place"] == place].iloc[0]
            floor = " و".join(FLOOR_NAMES.get(f.strip(), f) for f in r["floor"].split("و"))
            line = f"{place} موجود في الدور {floor}."
            if r["opens"]:
                line += f" مواعيد العمل من {r['opens']} لحد {r['closes']}."
            out.append(line)
        return "\n".join(out)

    def floor_info(self, ent, session, now):
        rooms = self.data["rooms"]
        here = rooms[rooms["floor"].str.contains(str(ent["floor"]))]["place"].tolist()
        if not here:
            return f"معنديش بيانات عن الدور {ent['floor']}."
        return f"الدور {FLOOR_NAMES.get(str(ent['floor']), ent['floor'])} فيه: " + "، ".join(here) + "."

    def free_rooms(self, ent, session, now):
        if not ent["day"]:
            return "قولي اليوم والساعة، مثلاً: فيه قاعة فاضية يوم الثلاثاء الساعة 11؟"
        rooms = self.data["rooms"]
        classrooms = ent["places"] or rooms[rooms["type"].isin(["مدرج", "سكشن", "معمل"])]["place"].tolist()
        sch = self.data["schedule"]
        day_rows = sch[sch["day"] == ent["day"]]

        def free_between(start, end):
            busy = day_rows[(day_rows["start"].map(minutes) < end) & (day_rows["end"].map(minutes) > start)]
            used = {room for rs in busy["rooms"] for room in rs}
            return [c for c in classrooms if c not in used]

        if ent["minutes"] is not None:
            free = free_between(ent["minutes"], ent["minutes"] + 1)
            hhmm = "%d:%02d" % (ent["minutes"] // 60, ent["minutes"] % 60)
            when = f"يوم {ent['day']} الساعة {time_text(hhmm)}"
            return (f"الأماكن الفاضية {when}: " + "، ".join(free)) if free else f"مفيش أماكن فاضية {when}."
        slots = sorted(set(zip(sch["start"], sch["end"])))
        out = [f"- من {time_text(s)} لـ {time_text(e)}: " + ("، ".join(free_between(minutes(s), minutes(e))) or "مفيش")
               for s, e in slots]
        return f"الأماكن الفاضية يوم {ent['day']}:\n" + "\n".join(out)
