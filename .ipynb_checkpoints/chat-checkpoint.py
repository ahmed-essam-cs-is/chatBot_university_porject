# -*- coding: utf-8 -*-
"""تجربة البوت في الترمينال من غير الموبايل:  python chat.py   (اكتب "خروج" علشان تقفل)"""
import sys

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
        print(f"البوت: {result['answer']}")
        print(f"       [نوع السؤال: {result['intent']} - {result['confidence']:.0%}]")
