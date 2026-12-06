# -*- coding: utf-8 -*-
"""تحميل البيانات من college_data.xlsx."""
import re

import pandas as pd

from .preprocessing import normalize

DEPARTMENTS = {
    "General": "الشعبة العامة",
    "ITM": "إدارة ونظم تكنولوجيا المعلومات",
    "BIS": "نظم معلومات الأعمال",
    "MBT": "تكنولوجيا الإدارة والأعمال",
}
DAYS = ["السبت", "الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"]


def split_doctors(text):
    """'د/ أ / د/ ب' أو 'م/ أ؛ د/ ب' -> ['د/ أ', 'د/ ب']"""
    parts = re.split(r"\s*؛\s*|\s+/\s+(?=\S*/)", str(text))
    return [p.strip() for p in parts if p.strip()]


def doctor_without_title(name):
    """'أ.م.د/ سارة أبو حشيش' -> 'سارة أبو حشيش'"""
    return re.sub(r"^\s*[^\s/]*/\s*", "", name).strip()


def load_data(path="college_data.xlsx"):
    """يرجّع dict فيه الجداول: students, schedule, rooms, courses, faq"""
    read = lambda sheet: pd.read_excel(path, sheet_name=sheet, dtype=str).fillna("")

    students = read("students")
    students["year"] = students["year"].astype(int)

    # المحاضرات والسكاشن في جدول واحد
    schedule = pd.concat([read("schedule"), read("sections")], ignore_index=True).fillna("")
    schedule["year"] = schedule["year"].astype(int)
    # رقم المجموعة: من عمود group (السكاشن) أو من اسم المادة "حزم تطبيقات مج 4"
    from_name = schedule["course"].str.extract(r"مج\s*(\d+)")[0].fillna("")
    schedule["group"] = schedule["group"].where(schedule["group"] != "", from_name)
    schedule["doctors"] = schedule["doctor"].map(split_doctors)
    schedule["rooms"] = schedule["room"].map(lambda r: [x.strip() for x in r.split("؛") if x.strip()])

    return {
        "students": students,
        "schedule": schedule,
        "rooms": read("rooms"),
        "courses": read("courses"),
        "faq": read("faq"),
    }
