# -*- coding: utf-8 -*-
"""
API بسيط علشان تطبيق الموبايل يكلّم الموديل.
    python api.py          -> شغال على http://<IP الجهاز>:5000

POST /chat
    body:     {"message": "جدولي النهارده", "session_id": "student-123"}
    response: {"answer": "...", "intent": "student_schedule", "confidence": 0.95}

POST /reset   body: {"session_id": "student-123"}   -> يمسح ذاكرة المحادثة
GET  /health                                          -> {"status": "ok"}

session_id: أي نص ثابت لكل مستخدم (مثلاً رقم الطالب أو id الجهاز).
البوت بيستخدمه علشان يفتكر اسم الطالب بين الرسايل.
"""
from flask import Flask, jsonify, request

from chatbot.bot import ChatBot

app = Flask(__name__)
app.json.ensure_ascii = False  # يرجّع العربي كحروف عربي مش أكواد زي ا
bot = ChatBot()
sessions = {}  # session_id -> بيانات المحادثة (في الذاكرة - بتتمسح لما السيرفر يقفل)


@app.post("/chat")
def chat():
    body = request.get_json(silent=True) or {}
    message = str(body.get("message", "")).strip()
    if not message:
        return jsonify({"error": "message is required"}), 400
    session = sessions.setdefault(str(body.get("session_id", "default")), {})
    return jsonify(bot.answer(message, session))


@app.post("/reset")
def reset():
    body = request.get_json(silent=True) or {}
    sessions.pop(str(body.get("session_id", "default")), None)
    return jsonify({"status": "ok"})


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.after_request
def allow_cross_origin(response):
    # لو التطبيق Flutter Web أو أي حاجة بتشتغل في المتصفح
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


if __name__ == "__main__":
    # host="0.0.0.0" علشان الموبايل اللي على نفس الشبكة (الـ WiFi) يقدر يوصل للسيرفر
    app.run(host="0.0.0.0", port=5000)
