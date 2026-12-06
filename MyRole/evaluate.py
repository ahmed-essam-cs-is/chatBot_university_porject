# -*- coding: utf-8 -*-
"""
تقييم البوت:
    python evaluate.py
1) أسئلة ملف copy 1.xlsx: هل الإجابة فيها المعلومة الصح؟
2) eval/test_cases.tsv: أسئلة جديدة بالعامية وفيها أخطاء إملائية (الموديل مشافهاش وهو بيتدرب)
"""
import re
from datetime import datetime

import pandas as pd

from chatbot.bot import ChatBot
from chatbot.preprocessing import tokenize

NOW = datetime(2026, 12, 1, 10, 0)  # يوم ثلاثاء الساعة 10 الصبح (ثابت علشان النتيجة متتغيرش)
IGNORE = {"من", "في", "و", "الي", "علي", "عن", "مع", "هو", "هي", "يوجد", "توجد", "موجود", "موجوده",
          "تعمل", "تفتح", "تغلق", "الساعه", "حتي", "هذا", "الطالب", "الطالبه", "ومجموعته", "مجموعتها"}


def contains_answer(expected, got):
    """الإجابة صح لو 80% على الأقل من كلمات الإجابة المتوقعة موجودة في رد البوت."""
    if "لا توجد مجموعة" in expected:  # البوت بيقولها بالعامية
        return "مفيش مجموعة" in got
    words = [w for w in tokenize(expected) if w not in IGNORE and (len(w) > 1 or w.isdigit())]
    got_words = set(tokenize(got))
    return sum(w in got_words for w in words) / max(1, len(words)) >= 0.8


bot = ChatBot()

# ---------------------------------------------------------------- 1) الملف الأصلي
df = pd.read_excel("copy 1.xlsx")
df["correct"] = [contains_answer(a, bot.answer(q, {}, NOW)["answer"]) for q, a in zip(df["question"], df["answer"])]
print(f"1) أسئلة الملف الأصلي: {df['correct'].mean():.1%}  ({df['correct'].sum()}/{len(df)})")
print(df.groupby("category")["correct"].mean().sort_values().head(5).map("{:.0%}".format).to_string(), "\n")

# ---------------------------------------------------------------- 2) أسئلة جديدة
cases = pd.read_csv("eval/test_cases.tsv", sep="\t", dtype=str).fillna("")
results = []
for c in cases.itertuples():
    session = {}
    if c.setup:
        bot.answer(c.setup, session, NOW)
    r = bot.answer(c.question, session, NOW)
    ok_intent = r["intent"] == c.expected_intent
    ok_answer = all(x in r["answer"] for x in c.must_contain.split(";;") if x) and \
        not any(x in r["answer"] for x in c.must_not_contain.split(";;") if x)
    results.append((c.question, c.expected_intent, r["intent"], ok_intent, ok_answer, r["answer"]))
res = pd.DataFrame(results, columns=["question", "expected", "predicted", "intent_ok", "answer_ok", "answer"])
print(f"2) أسئلة جديدة ({len(res)} سؤال):")
print(f"   نوع السؤال صح: {res['intent_ok'].mean():.1%}")
print(f"   الإجابة صح:    {res['answer_ok'].mean():.1%}")
for r in res[~(res["intent_ok"] & res["answer_ok"])].itertuples():
    print(f"   ✗ {r.question}  [{r.expected} -> {r.predicted}]\n       {r.answer[:150]!r}")
res.to_csv("eval/results.csv", index=False, encoding="utf-8-sig")
