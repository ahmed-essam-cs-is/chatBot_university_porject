from flask import Flask, render_template, request, jsonify, session
from chatbot.bot import ChatBot

app = Flask(__name__)

app.secret_key = "mtis_navigator_secret"

bot = ChatBot()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json()

    question = data.get("message", "").strip()

    if not question:
        return jsonify({"error": "اكتبي سؤالك أولاً"}), 400

    bot_session = session.get("bot_session", {})

    try:
        result = bot.answer(question, bot_session)

        session["bot_session"] = bot_session

        return jsonify({
            "answer": str(result["answer"]),
            "intent": result["intent"],
            "confidence": result["confidence"]
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)