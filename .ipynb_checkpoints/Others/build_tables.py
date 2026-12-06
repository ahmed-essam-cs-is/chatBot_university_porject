# -*- coding: utf-8 -*-
"""
يحوّل ملف الأسئلة والإجابات (copy 1.xlsx) إلى جداول منظمة يستخدمها الشات بوت:
students, schedule, sections, rooms, courses, faq + issues (مشاكل محتاجة مراجعة).

التشغيل:
    python build_tables.py                      # يقرأ copy 1.xlsx ويكتب college_data.xlsx
    python build_tables.py input.xlsx out.xlsx
"""
import re
import sys
import difflib
from collections import defaultdict

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

SRC = sys.argv[1] if len(sys.argv) > 1 else "copy 1.xlsx"
OUT = sys.argv[2] if len(sys.argv) > 2 else "college_data.xlsx"

DEPTS = {
    "الشعبة العامة": "General",
    "إدارة ونظم تكنولوجيا المعلومات": "ITM",
    "نظم معلومات الأعمال": "BIS",
    "تكنولوجيا الإدارة والأعمال": "MBT",
}
DEPT_NAME = {v: k for k, v in DEPTS.items()}
DEPT_ALT = "|".join(map(re.escape, DEPTS))
DAYS = ["السبت", "الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس"]
DAY_RE = "|".join(DAYS + ["الاثنين"])
FLOORS = {"الأول": 1, "الثاني": 2, "الثالث": 3, "الرابع": 4, "الخامس": 5}

# (course, dept, year) من أي صيغة: "... مادة|محاضرة <course> في <dept> السنة <n>"
COURSE_KEY_RE = re.compile(
    rf".*(?:مادة|محاضرة)\s+(?P<course>.+?)\s+في\s+(?P<dept>{DEPT_ALT})\s+السنة\s+(?P<year>\d)"
)
# (doctor, dept, year) من أسئلة "الدكتور فلان بيدرس إيه" / "المادة التي يدرسها فلان"
DOCTOR_KEY_RE = re.compile(
    rf".*(?:يدرسها|تدرسها|يدرّسها|تدرّسها|الدكتور|الدكتورة)\s+(?P<doctor>.+?)\s+(?:بيدرس إيه\s+|بتدرس إيه\s+)?في\s+(?P<dept>{DEPT_ALT})\s+السنة\s+(?P<year>\d)"
)
GROUP_RE = re.compile(r"مجموعة\s+(\d+)")
TIME_RE = re.compile(rf"(?P<day>{DAY_RE})[،,]?\s*من\s*(?P<start>\d{{1,2}}:\d{{2}})\s*-\s*(?P<end>\d{{1,2}}:\d{{2}})(?:[،,]\s*(?P<room>[^؛;]+))?")
MULTI_SEP = re.compile(r"\s*[؛;]\s*")
DESC_RE = re.compile(r"(?:مادة|مقرر)\s+(.+?)\s*[؟?]?$")
STUDENT_Q_RE = re.compile(r"^الطالب\s+(.+?)\s+في\s+(?:الفرقة|شعبة|مجموعة)\s")
STUDENT_A_RE = re.compile(r"الطالب/الطالبة\s+(.+?)\s+في الفرقة\s+(\d+)،\s*شعبة\s+(\w+)،\s*(?:ومجموعته/مجموعتها\s+(\d+)|ولا توجد مجموعة)")

issues = []


def issue(kind, category, key, details, rows):
    issues.append({
        "issue_type": kind,
        "category": category,
        "key": key,
        "details": details,
        "source_rows": ", ".join(str(r) for r in sorted(set(rows))),
    })


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().rstrip(".").strip()


def norm_day(d):
    return "الإثنين" if d == "الاثنين" else d


def to_24h(t):
    """مواعيد الكلية بين 8 الصبح و 7 بالليل: الساعة 1..7 معناها بعد الضهر."""
    h, m = map(int, t.split(":"))
    if h < 8:
        h += 12
    return f"{h:02d}:{m:02d}"


def parse_times(ans):
    """ترجع قائمة بالمواعيد (المادة ممكن يكون ليها أكثر من ميعاد مفصولين بـ ؛)."""
    return [{
        "day": norm_day(m["day"]),
        "start": to_24h(m["start"]),
        "end": to_24h(m["end"]),
        "room": norm(m["room"]) if m["room"] else None,
    } for m in TIME_RE.finditer(norm(ans))]


def parse_time(ans):
    t = parse_times(ans)
    return t[0] if t else None


def room_type(name):
    for t in ("مدرج", "سكشن", "معمل"):
        if name.startswith(t):
            return t
    return "مكتب/خدمة"


df = pd.read_excel(SRC)
df["row"] = df.index + 2  # رقم الصف في الإكسيل الأصلي
df["question"] = df["question"].map(norm)
df["answer"] = df["answer"].map(norm)

# ---------------------------------------------------------------- 1) الطلاب
students = {}
for r in df[df.category == "student_group"].itertuples():
    m = STUDENT_A_RE.search(r.answer)
    if not m:
        issue("صف لم يُقرأ", r.category, r.question, r.answer, [r.row])
        continue
    name, year, dept, group = m.groups()
    group = int(group) if group else None
    if name in students and students[name]["group"] != group:
        issue("اسم طالب مكرر ببيانات مختلفة", r.category, name,
              f"مجموعة {students[name]['group']} / مجموعة {group}", [r.row, students[name]["_row"]])
    students[name] = {"student_name": name, "year": int(year), "department": dept,
                      "group": group, "_row": r.row}

# مقارنة بإجابات أسئلة الفرقة والشعبة
for cat, field, rx in [("student_year", "year", r"الفرقة\s+(\d+)"),
                       ("student_department", "department", r"شعبة\s+(\w+)")]:
    for r in df[df.category == cat].itertuples():
        qm = STUDENT_Q_RE.match(r.question)
        am = re.search(rx, r.answer)
        if not (qm and am):
            issue("صف لم يُقرأ", cat, r.question, r.answer, [r.row])
            continue
        name = qm.group(1)
        val = int(am.group(1)) if field == "year" else am.group(1)
        if name not in students:
            issue("طالب موجود في سؤال واحد بس", cat, name, f"{field}={val}", [r.row])
        elif students[name][field] != val:
            issue("تعارض في بيانات طالب", cat, name,
                  f"{field}: {students[name][field]} في سؤال المجموعة / {val} هنا",
                  [r.row, students[name]["_row"]])

students_df = pd.DataFrame(students.values()).drop(columns="_row")
students_df.insert(3, "department_name", students_df["department"].map(DEPT_NAME))
students_df["group"] = students_df["group"].astype("Int64")
students_df = students_df.sort_values(["year", "department", "group", "student_name"], na_position="last").reset_index(drop=True)
no_group = students_df["group"].isna().sum()
if no_group:
    issue("طلاب من غير مجموعة", "student_group", f"{no_group} طالب",
          "الإجابة الأصلية: لا توجد مجموعة محددة له/لها. محتاجين المجموعة علشان البوت يطلع جدول السكاشن.", [])

# ---------------------------------------------------------------- 2) جدول المحاضرات
sched = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))  # key -> field -> value -> rows


def add(key, field, value, row):
    sched[key][field][value].add(row)


for r in df[df.category.isin(["الدكتور", "الموعد", "المكان", "اليوم"])].itertuples():
    m = COURSE_KEY_RE.match(r.question)
    if not m:
        issue("صف لم يُقرأ", r.category, r.question, r.answer, [r.row])
        continue
    key = (DEPTS[m["dept"]], int(m["year"]), norm(m["course"]))
    if r.category == "الدكتور":
        add(key, "doctor", r.answer, r.row)
    elif r.category == "المكان":
        add(key, "room", r.answer, r.row)
    elif r.category == "اليوم":
        add(key, "day", "؛ ".join(norm_day(d) for d in MULTI_SEP.split(r.answer)), r.row)
    else:  # الموعد
        if not parse_times(r.answer):
            issue("ميعاد مش واضح", r.category, " | ".join(map(str, key)), r.answer, [r.row])
            continue
        add(key, "time", r.answer, r.row)


def pick(key, field, label):
    vals = sched[key].get(field, {})
    if not vals:
        return ""
    if len(vals) > 1:
        issue(f"أكثر من {label} لنفس المادة", "schedule",
              f"{key[2]} | {DEPT_NAME[key[0]]} | السنة {key[1]}",
              " / ".join(f"{v} (صفوف {','.join(map(str, sorted(rs)[:5]))})" for v, rs in vals.items()),
              [x for rs in vals.values() for x in rs])
    # الأكثر تكراراً هو المعتمد مبدئياً
    return max(vals.items(), key=lambda kv: len(kv[1]))[0]


rows = []
for key in sorted(sched):
    dept, year, course = key
    label = f"{course} | {DEPT_NAME[dept]} | السنة {year}"
    all_rows = [x for v in sched[key].values() for rs in v.values() for x in rs]
    sessions = parse_times(pick(key, "time", "ميعاد"))
    doctor = pick(key, "doctor", "دكتور")
    if "غير موضح" in doctor or "غير محدد" in doctor:
        issue("معلومة ناقصة", "schedule", label, f"اسم الدكتور مش موجود (الإجابة الأصلية: {doctor})", all_rows)
        doctor = ""
    rooms = MULTI_SEP.split(pick(key, "room", "مكان"))
    days_answer = pick(key, "day", "يوم")
    if days_answer and sessions:
        days_from_time = {s["day"] for s in sessions}
        days_given = set(MULTI_SEP.split(days_answer))
        if days_from_time != days_given:
            issue("اليوم مش متطابق مع الميعاد", "schedule", label,
                  f"سؤال اليوم: {days_answer} — سؤال الميعاد: {'، '.join(sorted(days_from_time))}", all_rows)
    if len(sessions) > 1 and len(rooms) not in (1, len(sessions)):
        issue("مادة ليها أكثر من ميعاد ومش واضح كل ميعاد في أنهي مكان", "schedule", label,
              f"{len(sessions)} مواعيد / {len(rooms)} أماكن ({'؛ '.join(rooms)}) / الدكتور: {doctor}", all_rows)
    for i, s in enumerate(sessions or [{"day": "", "start": "", "end": "", "room": None}]):
        room = s["room"] or (rooms[i] if len(rooms) == len(sessions) else "؛ ".join(rooms))
        rows.append({
            "department": dept,
            "department_name": DEPT_NAME[dept],
            "year": year,
            "course": course,
            "doctor": doctor,
            "day": s["day"],
            "start": s["start"],
            "end": s["end"],
            "room": room,
        })
    for f, label in [("doctor", "الدكتور"), ("time", "الميعاد"), ("room", "المكان"), ("day", "اليوم")]:
        if not sched[key].get(f):
            issue("معلومة ناقصة", "schedule", f"{course} | {DEPT_NAME[dept]} | السنة {year}",
                  f"مفيش {label}", [x for v in sched[key].values() for rs in v.values() for x in rs])
schedule_df = pd.DataFrame(rows)
schedule_df.insert(0, "type", "محاضرة")
schedule_df["day_order"] = schedule_df["day"].map({d: i for i, d in enumerate(DAYS)})
schedule_df = schedule_df.sort_values(["department", "year", "day_order", "start", "course"]).drop(columns="day_order").reset_index(drop=True)

# أسماء مواد مكتوبة بأكثر من شكل (مثلاً "تحليل وتصميم مج 2" و "تحليل وتصميم نظم مج 2")
for (dept, year), g in schedule_df.groupby(["department", "year"]):
    names = sorted(set(g.course))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if re.sub(r"\d", "", a) == re.sub(r"\d", "", b):
                continue  # شبكات 1 / شبكات 2 ، مج 1 / مج 2
            if difflib.SequenceMatcher(None, a, b).ratio() >= 0.85:
                issue("اسم مادة ممكن يكون مكتوب بشكلين", "schedule", f"{DEPT_NAME[dept]} | السنة {year}",
                      f"{a}  ⟷  {b}", [])

# ---------------------------------------------------------------- 3) السكاشن / المجموعات
sec = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
for r in df[df.category.isin(["موعد المجموعة", "مكان المجموعة"])].itertuples():
    m, g = COURSE_KEY_RE.match(r.question), GROUP_RE.search(r.question)
    if not (m and g):
        issue("صف لم يُقرأ", r.category, r.question, r.answer, [r.row])
        continue
    key = (DEPTS[m["dept"]], int(m["year"]), norm(m["course"]), int(g.group(1)))
    if r.category == "مكان المجموعة":
        sec[key]["room"][r.answer].add(r.row)
    else:
        t = parse_time(r.answer)
        if not t:
            issue("ميعاد مش واضح", r.category, str(key), r.answer, [r.row])
            continue
        sec[key]["day"][t["day"]].add(r.row)
        sec[key]["time"][f'{t["start"]}-{t["end"]}'].add(r.row)

rows = []
for key in sorted(sec):
    dept, year, course, grp = key
    vals = {}
    for f in ("day", "time", "room"):
        v = sec[key].get(f, {})
        if len(v) > 1:
            issue("أكثر من قيمة لنفس المجموعة", "sections", f"{course} | مجموعة {grp}",
                  " / ".join(v), [x for rs in v.values() for x in rs])
        vals[f] = max(v.items(), key=lambda kv: len(kv[1]))[0] if v else ""
    rows.append({
        "type": "سكشن", "department": dept, "department_name": DEPT_NAME[dept], "year": year,
        "course": course, "group": grp, "day": vals["day"],
        "start": vals["time"].split("-")[0] if vals["time"] else "",
        "end": vals["time"].split("-")[1] if vals["time"] else "",
        "room": vals["room"],
    })
sections_df = pd.DataFrame(rows)

# ---------------------------------------------------------------- 4) الأماكن
places = {}
hours = defaultdict(dict)
for r in df[df.category == "Locations"].itertuples():
    m = re.match(r"^(?:يوجد|توجد)\s+(.+?)\s+في\s+الدور\s+(\S+)(?:\s+و\s*(\S+))?$", r.answer)
    if m:
        name = m.group(1)
        floors = [str(FLOORS.get(f, f)) for f in m.groups()[1:] if f]
        places[name] = {"place": name, "type": room_type(name), "floor": " و ".join(floors),
                        "source": "Locations"}
        continue
    m = re.match(r"^(.+?)\s+(تفتح|تغلق)\s+الساعة\s+(.+)$", r.answer)
    if m:
        hours[m.group(1)]["opens" if m.group(2) == "تفتح" else "closes"] = m.group(3)

for name, h in hours.items():
    if name in places:
        places[name]["opens"] = h.get("opens", "")
        places[name]["closes"] = h.get("closes", "")

# أماكن مستخدمة في الجدول ومش موجودة في Locations
used_rooms = defaultdict(list)
for frame in (schedule_df, sections_df):
    for rr in frame["room"]:
        for part in re.split(r"[؛;]", str(rr)):
            part = part.strip()
            if part:
                used_rooms[part].append(1)
for room in sorted(used_rooms):
    if room not in places:
        num = re.search(r"(\d)\d\d", room)
        places[room] = {"place": room, "type": room_type(room),
                        "floor": num.group(1) if num else "",
                        "source": "مستنتج من رقم القاعة - محتاج تأكيد"}
        issue("مكان مستخدم في الجدول ومش موجود في بيانات الأماكن", "rooms", room,
              f"الدور اتحسب من أول رقم ({places[room]['floor']}) - أكّده", [])
rooms_df = pd.DataFrame(places.values())
for c in ("opens", "closes"):
    if c not in rooms_df:
        rooms_df[c] = ""
rooms_df = rooms_df[["place", "type", "floor", "opens", "closes", "source"]].fillna("")
rooms_df["_t"] = rooms_df["type"].map({"مدرج": 0, "معمل": 1, "سكشن": 2}).fillna(3)
rooms_df = rooms_df.sort_values(["floor", "_t", "place"]).drop(columns="_t").reset_index(drop=True)

# ---------------------------------------------------------------- 5) المواد (نبذة) + تأكيد الدكاترة
desc = defaultdict(lambda: defaultdict(set))
for r in df[df.category == "نبذة"].itertuples():
    m = DESC_RE.search(r.question)
    if not m:
        issue("صف لم يُقرأ", r.category, r.question, r.answer, [r.row])
        continue
    desc[norm(m.group(1))][r.answer].add(r.row)
course_rows = []
for c in sorted(desc):
    # صيغ مختلفة لنفس النبذة (لكل شعبة) - مش تعارض، بناخد الأكثر تكراراً
    course_rows.append({"course": c, "description": max(desc[c].items(), key=lambda kv: len(kv[1]))[0]})
courses_df = pd.DataFrame(course_rows)
no_desc = sorted(set(schedule_df.course) | set(sections_df.course) if len(sections_df) else set(schedule_df.course))
no_desc = [c for c in no_desc if c not in desc]
for c in no_desc:
    issue("مادة في الجدول من غير نبذة", "courses", c, "", [])

# "الدكتور فلان بيدرس إيه" لازم يطابق جدول المحاضرات
doc_courses = defaultdict(set)
for row in schedule_df.itertuples():
    for d in re.split(r"\s*[؛;/]\s*(?=\S*\.?\S*/|م/|د/|أ)", row.doctor):
        doc_courses[(row.department, row.year, norm(d))].add(row.course)
    doc_courses[(row.department, row.year, row.doctor)].add(row.course)
inverse_q = defaultdict(lambda: defaultdict(set))
for r in df[df.category == "معلومة عن المادة"].itertuples():
    m = DOCTOR_KEY_RE.match(r.question)
    if not m:
        issue("صف لم يُقرأ", r.category, r.question, r.answer, [r.row])
        continue
    key = (DEPTS[m["dept"]], int(m["year"]), norm(m["doctor"]))
    inverse_q[r.question][r.answer].add(r.row)
    if key[2] in ("—", "-", ""):
        continue  # مادة من غير دكتور - متسجلة كمعلومة ناقصة في schedule
    listed = doc_courses.get(key, set())
    answers = {norm(a) for a in re.split(r"\s+و\s+|،", r.answer) if a.strip()}
    if not answers & listed and not any(a in r.answer for a in listed):
        issue("الدكتور والمادة مش متطابقين مع جدول المحاضرات", r.category,
              f"{key[2]} | {DEPT_NAME[key[0]]} | السنة {key[1]}",
              f"الإجابة: {r.answer} — في الجدول: {'، '.join(sorted(listed)) or 'لا شيء'}", [r.row])

# ---------------------------------------------------------------- 6) FAQ (الأسئلة العامة)
STRUCTURED = {"student_year", "student_department", "student_group", "الدكتور", "الموعد", "المكان",
              "اليوم", "معلومة عن المادة", "نبذة", "المجموعة", "موعد المجموعة", "مكان المجموعة"}
faq = df[~df.category.isin(STRUCTURED)][["category", "question", "answer", "row"]].copy()
faq = faq.drop_duplicates(["question", "answer"])
faq["answer_id"] = faq.groupby(["category", "answer"], sort=False).ngroup() + 1
faq = faq.rename(columns={"row": "source_row"})[["answer_id", "category", "question", "answer", "source_row"]]

# ---------------------------------------------------------------- 7) سؤال واحد بأكثر من إجابة (في كل الملف)
for q, g in df[df.category != "نبذة"].groupby("question"):
    if g.answer.nunique() > 1:
        issue("نفس السؤال بأكثر من إجابة", g.category.iloc[0], q, " / ".join(g.answer.unique()), g.row.tolist())

# ---------------------------------------------------------------- كتابة الملف
issues_df = pd.DataFrame(issues).drop_duplicates(["issue_type", "key", "details"])
order = ["تعارض في بيانات طالب", "اسم طالب مكرر ببيانات مختلفة", "أكثر من دكتور لنفس المادة",
         "أكثر من ميعاد لنفس المادة", "أكثر من يوم لنفس المادة", "أكثر من مكان لنفس المادة",
         "أكثر من قيمة لنفس المجموعة", "الدكتور والمادة مش متطابقين مع جدول المحاضرات",
         "نفس السؤال بأكثر من إجابة", "اسم مادة ممكن يكون مكتوب بشكلين",
         "مكان مستخدم في الجدول ومش موجود في بيانات الأماكن", "معلومة ناقصة",
         "مادة في الجدول من غير نبذة", "صف لم يُقرأ"]
issues_df["_o"] = issues_df.issue_type.map({k: i for i, k in enumerate(order)}).fillna(99)
issues_df = issues_df.sort_values(["_o", "key"]).drop(columns="_o").reset_index(drop=True)

readme = [
    ("الشيت", "فيه إيه", "عدد الصفوف"),
    ("students", "كل طالب: الفرقة، الشعبة، المجموعة. البوت يدوّر هنا بالاسم.", len(students_df)),
    ("schedule", "جدول المحاضرات: المادة، الشعبة، السنة، الدكتور، اليوم، من، إلى، المكان. المواعيد بنظام 24 ساعة.", len(schedule_df)),
    ("sections", "السكاشن/المعامل لكل مجموعة: اليوم والميعاد والمكان.", len(sections_df)),
    ("rooms", "كل مكان في الكلية والدور بتاعه ومواعيد العمل لو موجودة.", len(rooms_df)),
    ("courses", "نبذة عن كل مادة.", len(courses_df)),
    ("faq", "الأسئلة العامة اللي مش جدول (تسجيل، ساعات معتمدة، مجتمعات طلابية، تدريب...). answer_id بيجمع الصيغ المختلفة لنفس الإجابة.", len(faq)),
    ("issues", "حاجات في البيانات الأصلية محتاجة مراجعة وتصحيح. لما القيم بتتعارض، الجداول بتاخد القيمة الأكثر تكراراً لحد ما تصححها.", len(issues_df)),
    ("", "", ""),
    ("المصدر", f"اتولّد تلقائياً من {SRC} بالسكريبت build_tables.py. source_rows = رقم الصف في الملف الأصلي.", ""),
    ("ملاحظة", "بعد كده عدّل في الجداول دي مباشرة (مش في الأسئلة)، والبوت هيقرأ منها.", ""),
    ("مواد ليها أكثر من ميعاد", "كل ميعاد في صف لوحده. لو عدد الأماكن زي عدد المواعيد، أول مكان اتربط بأول ميعاد وهكذا (افتراض - راجعه). لو مختلف، المكان مكتوب كله مفصول بـ ؛ والمادة موجودة في issues.", ""),
]

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF")
BODY_FONT = Font(name="Arial")
WIDTH_CAP = {"answer": 70, "description": 70, "details": 80, "question": 60, "key": 45, "source_rows": 30}

wb = Workbook()
wb.remove(wb.active)


def write_sheet(name, frame_or_rows, header=True):
    ws = wb.create_sheet(name)
    ws.sheet_view.rightToLeft = True
    if isinstance(frame_or_rows, pd.DataFrame):
        data = [list(frame_or_rows.columns)] + frame_or_rows.astype(object).where(frame_or_rows.notna(), "").values.tolist()
    else:
        data = [list(r) for r in frame_or_rows]
    for r in data:
        ws.append(r)
    for row in ws.iter_rows():
        for c in row:
            c.font = BODY_FONT
            c.alignment = Alignment(vertical="top", wrap_text=True, horizontal="right")
    if header:
        for c in ws[1]:
            c.font, c.fill = HEADER_FONT, HEADER_FILL
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
    for i, col in enumerate(data[0], 1):
        longest = max(len(str(r[i - 1])) for r in data if len(r) >= i)
        cap = WIDTH_CAP.get(str(col), 40)
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, longest + 2), cap)
    return ws


write_sheet("README", readme)
write_sheet("students", students_df)
write_sheet("schedule", schedule_df)
write_sheet("sections", sections_df)
write_sheet("rooms", rooms_df)
write_sheet("courses", courses_df)
write_sheet("faq", faq)
write_sheet("issues", issues_df)
wb.save(OUT)

print(f"wrote {OUT}")
for name, frame in [("students", students_df), ("schedule", schedule_df), ("sections", sections_df),
                    ("rooms", rooms_df), ("courses", courses_df), ("faq", faq), ("issues", issues_df)]:
    print(f"  {name:10s} {len(frame)}")
print(issues_df.issue_type.value_counts().to_string())
