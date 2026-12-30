// Change these three IDs to match your index.html
const input = document.getElementById("chat-input");
const button = document.getElementById("chat-send");
const box = document.getElementById("chat-box");

function addMessage(sender, text) {
  const line = document.createElement("p");
  line.className = sender === "You" ? "user" : "bot";
  line.textContent = text;
  box.appendChild(line);
  box.scrollTop = box.scrollHeight;
}

async function sendMessage(spoken = false) {
  const message = input.value.trim();
  if (!message) return;
  addMessage("You", message);
  input.value = "";
  try {
    const res = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const data = await res.json();
    addMessage("Bot", data.reply);
    if (data.sky) document.body.classList.toggle("rain", data.sky === "rain");
    if (spoken === true) speak(data.reply, data.lang); // voice only for mic questions
  } catch {
    addMessage("Bot", "Could not reach the server.");
  }
}

button.addEventListener("click", () => sendMessage());
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    sendMessage();
  }
});

// ---- Voice: language menu + mic button (added next to the send button) ----
const LANGS = { en: "en-IN", te: "te-IN", hi: "hi-IN", ta: "ta-IN" };

const menu = document.createElement("select");
[["en", "English"], ["te", "తెలుగు"], ["hi", "हिन्दी"], ["ta", "தமிழ்"]].forEach(([code, name]) =>
  menu.add(new Option(name, code))
);
const mic = document.createElement("button");
mic.type = "button";
mic.textContent = "🎤";
button.after(menu, mic);

function speak(text, lang) {
  speechSynthesis.cancel();
  const speech = new SpeechSynthesisUtterance(text);
  speech.lang = LANGS[lang] || "en-IN";
  speechSynthesis.speak(speech);
}

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Recognition) {
  const recognition = new Recognition();
  recognition.onresult = (e) => {
    input.value = e.results[0][0].transcript;
    sendMessage(true);
  };
  recognition.onerror = (e) => addMessage("Bot", `Mic error: ${e.error}`);
  mic.addEventListener("click", () => {
    recognition.lang = LANGS[menu.value];
    recognition.start();
  });
} else {
  mic.disabled = true;
  mic.title = "Voice input is not supported in this browser";
}

// Night sky between 7 pm and 6 am (device time)
const hour = new Date().getHours();
document.body.classList.toggle("night", hour >= 19 || hour < 6);
