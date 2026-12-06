# -*- coding: utf-8 -*-
"""
الخطوة 3: تصنيف نوع السؤال (Intent Classification)
    النص بعد الإخفاء  ->  TF-IDF (character n-grams)  ->  Naive Bayes أو Logistic Regression  ->  نوع السؤال

بيانات التدريب:
  1) أسئلة ملف copy 1.xlsx (كل category ليها نوع سؤال)
  2) intent_examples.csv: أمثلة بالعامية إحنا كاتبينها لأنواع أسئلة مش موجودة في الملف
"""
import pickle

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

from .preprocessing import normalize

# أنواع الأسئلة
INTENTS = {
    "greeting": "تحية / شكر / مساعدة",
    "student_info": "بيانات طالب (الفرقة والشعبة والمجموعة)",
    "student_schedule": "جدول الطالب",
    "course_doctor": "دكتور المادة",
    "course_time": "ميعاد المادة",
    "course_place": "مكان المادة",
    "course_desc": "نبذة عن المادة",
    "doctor_courses": "مواد وجدول الدكتور",
    "place_info": "مكان مكتب أو قاعة",
    "floor_info": "الدور فيه إيه",
    "free_rooms": "القاعات الفاضية",
    "faq": "سؤال عام",
}

# كل category في ملف الأسئلة الأصلي -> نوع السؤال
CATEGORY_TO_INTENT = {
    "student_year": "student_info", "student_department": "student_info", "student_group": "student_info",
    "الدكتور": "course_doctor",
    "الموعد": "course_time", "اليوم": "course_time", "موعد المجموعة": "course_time", "المجموعة": "course_time",
    "المكان": "course_place", "مكان المجموعة": "course_place",
    "نبذة": "course_desc",
    "معلومة عن المادة": "doctor_courses",
    "Locations": "place_info",
}


def build_training_data(questions_file, examples_file, extractor):
    """يرجّع DataFrame فيه text (السؤال بعد الإخفاء) و intent."""
    rows = []
    df = pd.read_excel(questions_file)
    for category, question in zip(df["category"], df["question"]):
        ent = extractor.extract(question)
        intent = CATEGORY_TO_INTENT.get(category, "faq")  # أي category تانية = سؤال عام
        if intent == "place_info" and ent["floor"] and not ent["places"]:
            intent = "floor_info"  # "ما الموجود في الدور الأول؟"
        rows.append((ent["masked"], intent))

    examples = pd.read_csv(examples_file)
    for text, intent in zip(examples["text"], examples["intent"]):
        rows.append((normalize(text), intent))

    data = pd.DataFrame(rows, columns=["text", "intent"])
    # بعد إخفاء الأسماء أسئلة كتير بتبقى نفس الجملة ("الطالب xstudent في الفرقه كام") - بنشيل المكرر
    return data.drop_duplicates().reset_index(drop=True)


def make_model(kind="logistic_regression"):
    # character n-grams بتتعامل كويس مع العربي: "بيدرس" و"يدرس" و"بتدرس" بيشتركوا في حروف كتير
    tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
    if kind == "naive_bayes":
        classifier = MultinomialNB(alpha=0.1)
    else:
        classifier = LogisticRegression(max_iter=2000, C=10, class_weight="balanced")
    return Pipeline([("tfidf", tfidf), ("classifier", classifier)])


class IntentClassifier:
    def __init__(self, model):
        self.model = model

    def predict(self, masked_text):
        """يرجّع كل الأنواع مرتبة بالاحتمال: [(intent, probability), ...]"""
        probs = self.model.predict_proba([masked_text])[0]
        return sorted(zip(self.model.classes_, probs), key=lambda x: -x[1])

    def save(self, path):
        with open(path, "wb") as f:
            pickle.dump(self.model, f)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls(pickle.load(f))
