# -*- coding: utf-8 -*-
"""تجربة البوت في الترمينال من غير الموبايل:  python chat.py   (اكتب "خروج" علشان تقفل)"""
import sys
import arabic_reshaper
from bidi.algorithm import get_display
sys.stdout.reconfigure(encoding="utf-8")
sys.stdin.reconfigure(encoding="utf-8")
from chatbot.bot import ChatBot


bot = ChatBot()
session = {}
print("مساعد الكلية - اكتب سؤالك")
while True:
    question = input("\nانت: ").strip()
    if question in ("خروج", "exit"):
        break
    if question:
        result = bot.answer(question, session)

        answer = str(result['answer'])

        full_answer = "البوت: " + answer

        reshaped_answer = arabic_reshaper.reshape(full_answer)
        display_answer = get_display(reshaped_answer, base_dir='R')

        print(display_answer)
        print(f"Intent: {result['intent']} - Confidence: {result['confidence']:.0%}")