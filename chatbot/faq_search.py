# -*- coding: utf-8 -*-
"""
الخطوة 4 (للأسئلة العامة): Information Retrieval بالـ TF-IDF و Cosine Similarity
بنحوّل كل سؤال في الـ FAQ لـ vector، وسؤال المستخدم لـ vector، وناخد إجابة أقرب سؤال.
لو التشابه ضعيف بنقول "معنديش إجابة" بدل ما نجاوب غلط.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .preprocessing import tokenize, remove_stopwords


def clean(text):
    return " ".join(remove_stopwords(tokenize(text)))


class FAQSearch:
    MIN_SCORE = 0.30     # أقل من كده = مش لاقي إجابة
    SURE_SCORE = 0.80    # أعلى من كده = السؤال تقريباً موجود حرفياً في الـ FAQ

    def __init__(self, faq):
        self.questions = list(faq["question"])
        self.answers = list(faq["answer"])
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform([clean(q) for q in self.questions])

    def search(self, question):
        """يرجّع (الإجابة, درجة التشابه, السؤال الأقرب)"""
        scores = cosine_similarity(self.vectorizer.transform([clean(question)]), self.matrix)[0]
        best = scores.argmax()
        return self.answers[best], float(scores[best]), self.questions[best]
