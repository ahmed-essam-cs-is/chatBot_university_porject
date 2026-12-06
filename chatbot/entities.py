# -*- coding: utf-8 -*-
"""
الخطوة 2: استخراج الكيانات (Named Entity Recognition) بطريقة القاموس (Dictionary / Gazetteer)
بندوّر في السؤال على أسماء موجودة في الجداول: مواد، دكاترة، طلاب، أماكن، شعب
+ Regular Expressions للحاجات اللي ليها شكل ثابت: السنة، المجموعة، اليوم، الساعة، الدور.

كل كيان بنلاقيه بنستبدله برمز (xcourse, xstudent, ...) - ده اسمه Entity Masking:
    "مين دكتور مادة قواعد البيانات" -> "مين دكتور ماده xcourse"
كده المصنّف (الخطوة 3) بيتعلم شكل السؤال مش الأسماء، فأي مادة جديدة تتضاف للجدول هيفهمها.
"""
import re
from datetime import datetime
from difflib import SequenceMatcher

from .data import doctor_without_title
from .preprocessing import normalize, remove_al

# أشكال مختلفة لأسماء الشعب
DEPT_NAMES = {
    "الشعبه العامه": "General", "شعبه عامه": "General", "جنرال": "General", "general": "General",
    "اداره ونظم تكنولوجيا المعلومات": "ITM", "اداره نظم تكنولوجيا المعلومات": "ITM", "itm": "ITM",
    "نظم معلومات الاعمال": "BIS", "bis": "BIS",
    "تكنولوجيا الاداره والاعمال": "MBT", "mbt": "MBT",
}
# أسماء مختصرة للمواد بيستخدمها الطلبة
COURSE_NICKNAMES = {
    "داتا بيز": "قواعد البيانات", "الداتا بيز": "قواعد البيانات", "database": "قواعد البيانات",
    "nlp": "معالجة اللغات الطبيعية", "ai": "الذكاء الاصطناعي", "ml": "تعلم الآلة",
    "machine learning": "تعلم الآلة", "iot": "إنترنت الأشياء", "computer vision": "الرؤية بالحاسب",
    "داتا ساينس": "مقدمة في علم البيانات", "انجليزي": "لغة إنجليزية", "english": "لغة إنجليزية",
}
# أسماء تانية للأماكن
PLACE_NICKNAMES = {
    "شيون الطلاب": "شؤون الطلاب", "الخزينه": "الخزنة", "العميد": "مكتب العميد",
    "الوكيل": "مكتب الوكيل", "الامين": "مكتب الأمين", "مكاتب الدكاتره": "بعض مكاتب الدكاترة",
}
TITLES = r"(?:د|دكتور|دكتوره|الدكتور|الدكتوره|م|مهندس|مهندسه|استاذ|استاذه|ا|ام|اد)"
NUMBERS = {"1": 1, "اولي": 1, "الاولي": 1, "اول": 1, "2": 2, "تانيه": 2, "ثانيه": 2, "التانيه": 2, "الثانيه": 2,
           "3": 3, "تالته": 3, "ثالثه": 3, "التالته": 3, "الثالثه": 3, "4": 4, "رابعه": 4, "الرابعه": 4}
FLOORS = {"الاول": 1, "الارضي": 1, "التاني": 2, "الثاني": 2, "التالت": 3, "الثالث": 3, "الرابع": 4,
          "1": 1, "2": 2, "3": 3, "4": 4}
DAY_WORDS = {
    "السبت": "السبت", "الاحد": "الأحد", "يوم الحد": "الأحد", "الاثنين": "الإثنين", "الاتنين": "الإثنين",
    "الثلاثاء": "الثلاثاء", "التلات": "الثلاثاء", "التلاتاء": "الثلاثاء", "الاربعاء": "الأربعاء",
    "الاربع": "الأربعاء", "الخميس": "الخميس", "الجمعه": "الجمعة",
}
RELATIVE_DAYS = {"النهارده": 0, "انهارده": 0, "بكره": 1, "بكرا": 1}
NOW_WORDS = r"(?:دلوقتي|دلوقت|حاليا|الان|الجايه|الجاي)"
FREE_WORDS = r"(?:فاضي|فاضيه|الفاضيه|متاح|متاحه|المتاحه)"
SELF_WORDS = r"(?:انا|اسمي|جدولي|محاضراتي|بتاعي|بتاعتي|عندي)"
WEEKDAYS_PY = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]  # Python: Monday=0


def find(phrase, text):
    """يدوّر على phrase ككلمات كاملة جوه text."""
    return re.search(rf"(?<!\S){re.escape(phrase)}(?!\S)", text)


def replace(text, start, end, placeholder):
    return re.sub(r"\s+", " ", text[:start] + f" {placeholder} " + text[end:]).strip()


class EntityExtractor:
    def __init__(self, data):
        # ---- قاموس المواد: الشكل المكتوب -> أسماء المواد
        self.courses = {}
        names = set(data["schedule"]["course"]) | set(data["courses"]["course"])
        for name in names:
            n = normalize(name)
            base = re.sub(r"\s*مج\s*\d+$", "", n)  # "حزم تطبيقات مج 1" -> "حزم تطبيقات"
            for form in {n, remove_al(n), base, remove_al(base)}:
                self.courses.setdefault(form, set()).add(name)
        for nick, name in COURSE_NICKNAMES.items():
            if name in names:
                self.courses.setdefault(normalize(nick), set()).add(name)

        # ---- الدكاترة: الاسم من غير لقب
        self.doctors = sorted({doctor_without_title(d) for ds in data["schedule"]["doctors"] for d in ds})

        # ---- الطلاب: فهرس بأول كلمة في الاسم علشان البحث يبقى سريع
        self.students = {}
        for name in data["students"]["student_name"]:
            words = normalize(name).split()
            self.students.setdefault(words[0], []).append((name, words))

        # ---- الأماكن
        self.places = {normalize(p): p for p in data["rooms"]["place"]}
        for nick, place in PLACE_NICKNAMES.items():
            self.places[normalize(nick)] = place

    # ------------------------------------------------------------------
    def find_courses(self, text):
        found = []
        for form in sorted(self.courses, key=len, reverse=True):  # الأطول الأول
            m = find(form, text)
            if m:
                found += self.courses[form]
                text = replace(text, m.start(), m.end(), "xcourse")
        if not found:  # تصحيح الأخطاء الإملائية: "قواعد البينات" ≈ "قواعد البيانات"
            text, found = self.find_course_with_typo(text)
        return text, sorted(set(found))

    def find_course_with_typo(self, text):
        words = text.split()
        best = (0.85, None, None)  # أقل نسبة تشابه مقبولة 85%
        for form, names in self.courses.items():
            n = len(form.split())
            if n < 2:
                continue
            for i in range(len(words) - n + 1):
                window = " ".join(words[i:i + n])
                score = SequenceMatcher(None, form, window).ratio()
                if score > best[0]:
                    best = (score, names, (i, i + n))
        if best[1] is None:
            return text, []
        i, j = best[2]
        return " ".join(words[:i] + ["xcourse"] + words[j:]), list(best[1])

    def find_doctors(self, text):
        found = []
        # 1) الاسم كامل: "لمياء المشاوي" أو "د لمياء المشاوي"
        for doc in sorted(self.doctors, key=len, reverse=True):
            name = normalize(doc)
            if len(name.split()) < 2:
                continue
            m = re.search(rf"(?<!\S)(?:{TITLES}\s+)*{re.escape(name)}(?!\S)", text)
            if m:
                found.append(doc)
                text = replace(text, m.start(), m.end(), "xdoctor")
        # 2) لقب + الاسم الأول بس: "دكتوره ساره"
        if not found:
            for doc in self.doctors:
                first = normalize(doc).split()[0]
                m = re.search(rf"(?<!\S)(?:{TITLES}\s+)+{re.escape(first)}(?!\S)", text)
                if m:
                    found.append(doc)
            if found:
                first = normalize(found[0]).split()[0]
                m = re.search(rf"(?<!\S)(?:{TITLES}\s+)+{re.escape(first)}(?!\S)", text)
                text = replace(text, m.start(), m.end(), "xdoctor")
        return text, found

    def find_student(self, text):
        """بنقارن أول كلمات من اسم كل طالب بالسؤال. لازم كلمتين على الأقل."""
        words = text.split()
        best_len, matches, span = 1, [], None
        for i, w in enumerate(words):
            for name, name_words in self.students.get(w, []):
                k = 0
                while k < len(name_words) and i + k < len(words) and words[i + k] == name_words[k]:
                    k += 1
                if k > best_len:
                    best_len, matches, span = k, [], (i, i + k)
                if k == best_len and k >= 2:
                    matches.append((name, len(name_words)))
        if not matches:
            return text, None, []
        full = [n for n, length in matches if length == best_len]   # كتب الاسم كامل
        candidates = sorted({n for n, _ in matches})
        student = full[0] if len(full) == 1 else (candidates[0] if len(candidates) == 1 else None)
        i, j = span
        return " ".join(words[:i] + ["xstudent"] + words[j:]), student, candidates

    def find_places(self, text):
        found = []
        for form in sorted(self.places, key=len, reverse=True):
            m = find(form, text)
            if m:
                found.append(self.places[form])
                text = replace(text, m.start(), m.end(), "xplace")
        # رقم قاعة لوحده: "202" أو "قاعه 202"
        for m in re.finditer(r"(?<!\S)(?:(سكشن|معمل|لاب|قاعه|مدرج)\s+)?(\d{3})(?!\S)", text):
            rooms = [p for p in self.places.values() if p.endswith(" " + m.group(2))]
            kind = {"لاب": "معمل"}.get(m.group(1), m.group(1))
            if kind in ("سكشن", "معمل"):
                rooms = [r for r in rooms if r.startswith(kind)] or rooms
            if rooms:
                found += sorted(set(rooms))
                text = replace(text, m.start(), m.end(), "xplace")
                break
        return text, sorted(set(found))

    # ------------------------------------------------------------------
    def extract(self, question, now=None):
        now = now or datetime.now()
        text = normalize(question)
        ent = {"text": text}

        text, ent["courses"] = self.find_courses(text)
        text, ent["doctors"] = self.find_doctors(text)
        text, ent["student"], ent["student_candidates"] = self.find_student(text)
        text, ent["places"] = self.find_places(text)

        ent["dept"] = None
        for form, code in sorted(DEPT_NAMES.items(), key=lambda kv: -len(kv[0])):
            m = find(form, text)
            if m:
                ent["dept"] = code
                text = replace(text, m.start(), m.end(), "xdept")
                break

        # السنة: "سنه 3" / "الفرقه التالته" / "تالته itm"
        ent["year"] = None
        nums = "|".join(sorted(NUMBERS, key=len, reverse=True))
        m = (re.search(rf"(?<!\S)(?:ال)?(?:سنه|فرقه)\s*({nums})(?!\S)", text)
             or re.search(rf"(?<!\S)(?<!مجموعه )(?<!جروب )(?<!مج )({nums})(?=\s+xdept)", text)
             or re.search(rf"(?<=xdept\s)({nums})(?!\S)", text))
        if m:
            ent["year"] = NUMBERS[m.group(1)]
            text = replace(text, m.start(), m.end(), "xyear")

        ent["group"] = None
        m = re.search(r"(?<!\S)(?:ال)?(?:مجموعه|جروب|مج)\s*(\d{1,2})(?!\S)", text)
        if m:
            ent["group"] = int(m.group(1))
            text = replace(text, m.start(), m.end(), "xgroup")

        ent["floor"] = None
        m = re.search(rf"(?<!\S)(?:ال)?دور\s*({'|'.join(FLOORS)})(?!\S)", text)
        if m:
            ent["floor"] = FLOORS[m.group(1)]
            text = replace(text, m.start(), m.end(), "xfloor")

        ent["day"] = None
        for word, day in list(DAY_WORDS.items()) + [(w, None) for w in RELATIVE_DAYS]:
            m = find(word, text)
            if m:
                ent["day"] = day or WEEKDAYS_PY[(now.weekday() + RELATIVE_DAYS[word]) % 7]
                text = replace(text, m.start(), m.end(), "xday")
                break

        # الساعة: "الساعه 11" / "الساعه 3" (يعني 3 العصر) / "دلوقتي"
        ent["minutes"] = None
        m = re.search(r"(?<!\S)(?:ال)?ساعه\s*(\d{1,2})(?:\s+(\d{2}))?(?!\S)", text)
        if m:
            hour = int(m.group(1))
            hour = hour + 12 if 1 <= hour < 8 else hour
            ent["minutes"] = hour * 60 + int(m.group(2) or 0)
            text = replace(text, m.start(), m.end(), "xtime")
        ent["next"] = bool(re.search(r"(?<!\S)(?:الجايه|الجاي)(?!\S)", text))
        m = re.search(rf"(?<!\S){NOW_WORDS}(?!\S)", text)
        if m:
            ent["minutes"] = now.hour * 60 + now.minute
            ent["day"] = ent["day"] or WEEKDAYS_PY[now.weekday()]
            text = replace(text, m.start(), m.end(), "xtime")

        ent["free"] = bool(re.search(rf"(?<!\S){FREE_WORDS}(?!\S)", text))
        ent["about_me"] = bool(re.search(rf"(?<!\S){SELF_WORDS}(?!\S)", text))
        ent["masked"] = text
        return ent
