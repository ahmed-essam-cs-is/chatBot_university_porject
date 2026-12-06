# -*- coding: utf-8 -*-
"""
الخطوة 1: تجهيز النص (Text Preprocessing)
- Normalization: توحيد أشكال الحروف العربية
- Tokenization: تقسيم الجملة لكلمات
- Stop words: كلمات شائعة ملهاش معنى مهم
"""
import re

# كلمات شائعة (فصحى + عامية). مش بنشيلها من سؤال المصنّف لأن كلمات زي "فين" و"امتى" و"مين"
# هي اللي بتحدد نوع السؤال، لكن بنشيلها في البحث في الأسئلة العامة.
STOPWORDS = {
    "في", "من", "علي", "الي", "عن", "مع", "و", "او", "ثم", "هل", "ما", "ماذا", "هو", "هي", "هم", "انا",
    "انت", "ده", "دي", "دا", "اللي", "الذي", "التي", "هذا", "هذه", "ذلك", "تلك", "كان", "يكون", "لو",
    "سمحت", "ممكن", "اعرف", "عايز", "عاوز", "محتاج", "حضرتك", "يا", "بقي", "طب", "طيب", "يعني", "بس",
    "كده", "كدا", "اي", "ايه", "اية", "قد", "لقد", "ان", "إن", "لا", "لم", "لن", "كل", "بعض",
}


def normalize(text: str) -> str:
    """توحيد الكتابة علشان "أحمد" و"احمد" و"إحمد" يبقوا كلمة واحدة."""
    text = str(text)
    text = re.sub(r"[ً-ْٰـ]", "", text)       # شيل التشكيل والتطويل (ـ)
    text = re.sub("[إأآ]", "ا", text)                                # أ إ آ -> ا
    text = text.replace("ى", "ي").replace("ة", "ه")                  # ى -> ي ، ة -> ه
    text = text.replace("ؤ", "و").replace("ئ", "ي")
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))  # أرقام هندية -> عربية
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)                             # شيل علامات الترقيم ؟ ، . /
    text = re.sub(r"(?<=[^\W\d])(?=\d)|(?<=\d)(?=[^\W\d])", " ", text)  # "سكشن202" -> "سكشن 202"
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> list[str]:
    return normalize(text).split()


def remove_stopwords(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t not in STOPWORDS]


def remove_al(text: str) -> str:
    """شيل "ال" من أول الكلمة (stemming بسيط): "الرؤيه بالحاسب" -> "رؤيه بالحاسب"."""
    return " ".join(w[2:] if w.startswith("ال") and len(w) > 4 else w for w in text.split())
