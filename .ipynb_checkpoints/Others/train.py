# -*- coding: utf-8 -*-
"""
تدريب مصنّف نوع السؤال:
    python train.py
1) يجهّز بيانات التدريب (أسئلة copy 1.xlsx + intent_examples.csv) بعد إخفاء الأسماء
2) يقارن Naive Bayes و Logistic Regression بالـ cross-validation
3) يطبع classification report ويحفظ الأحسن في models/intent_model.pkl
"""
from pathlib import Path

from sklearn.metrics import classification_report
from sklearn.model_selection import cross_val_score, train_test_split

from chatbot.data import load_data
from chatbot.entities import EntityExtractor
from chatbot.intent_classifier import IntentClassifier, build_training_data, make_model

ROOT = Path(__file__).resolve().parent

extractor = EntityExtractor(load_data(ROOT / "college_data.xlsx"))
data = build_training_data(ROOT / "copy 1.xlsx", ROOT / "intent_examples.csv", extractor)
(ROOT / "models").mkdir(exist_ok=True)
data.to_csv(ROOT / "models" / "training_data.csv", index=False, encoding="utf-8-sig")
print(f"عدد أمثلة التدريب: {len(data)}")
print(data["intent"].value_counts().to_string(), "\n")

# مقارنة الموديلين (5-fold cross-validation)
results = {}
for kind in ["naive_bayes", "logistic_regression"]:
    scores = cross_val_score(make_model(kind), data["text"], data["intent"], cv=5)
    results[kind] = scores.mean()
    print(f"{kind:20s} accuracy = {scores.mean():.3f}")
best = max(results, key=results.get)
print(f"\nالأحسن: {best}\n")

# تقرير مفصّل على 20% من البيانات الموديل مشافهاش
x_train, x_test, y_train, y_test = train_test_split(
    data["text"], data["intent"], test_size=0.2, random_state=42, stratify=data["intent"])
model = make_model(best).fit(x_train, y_train)
print(classification_report(y_test, model.predict(x_test), zero_division=0))

# التدريب النهائي على كل البيانات
IntentClassifier(make_model(best).fit(data["text"], data["intent"])).save(ROOT / "models" / "intent_model.pkl")
print("اتحفظ: models/intent_model.pkl")
