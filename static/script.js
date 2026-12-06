const homeScreen = document.getElementById("homeScreen");
const chatScreen = document.getElementById("chatScreen");
const messages = document.getElementById("messages");
const userInput = document.getElementById("userInput");

function openChat() {
    homeScreen.classList.add("hidden");
    chatScreen.classList.remove("hidden");
}

function goHome() {
    chatScreen.classList.add("hidden");
    homeScreen.classList.remove("hidden");
}

function sendSuggestion(text) {
    openChat();
    userInput.value = text;
    sendMessage();
}

function addMessage(text, type) {
    const message = document.createElement("div");

    message.className = type === "user"
        ? "user-message"
        : "bot-message";

    message.textContent = text;

    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;
}

async function sendMessage() {

    const question = userInput.value.trim();

    if (!question) return;

    addMessage(question, "user");

    userInput.value = "";

    const loading = document.createElement("div");
    loading.className = "bot-message";
    loading.textContent = "جاري التفكير...";

    messages.appendChild(loading);

    try {

        const response = await fetch("/api/chat", {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                message: question
            })
        });

        const data = await response.json();

        loading.remove();

        if (!response.ok) {
            throw new Error(data.error || "حدث خطأ");
        }

        addMessage(data.answer, "bot");

    } catch (error) {

        loading.textContent = "حصل خطأ في الاتصال بالمساعد.";

        console.error(error);
    }
}