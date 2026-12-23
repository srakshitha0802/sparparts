/* SmartSpare AI — Floating Glassy Chatbot & Voice Agent */
(function () {
  const style = document.createElement("style");
  style.textContent = `
    #ss-chat-fab {
      position: fixed; right: 26px; bottom: 26px; z-index: 9999;
      width: 58px; height: 58px; border-radius: 50%;
      background: linear-gradient(135deg, #0284c7, #10b981);
      color: #fff; border: 1px solid rgba(255,255,255,0.35);
      box-shadow: 0 10px 30px rgba(2, 132, 199, 0.45);
      font-size: 24px; cursor: pointer; display: grid; place-items: center;
      transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    #ss-chat-fab:hover { transform: scale(1.07); box-shadow: 0 14px 36px rgba(16, 185, 129, 0.5); }
    #ss-chat-panel {
      position: fixed; right: 26px; bottom: 96px; z-index: 9999;
      width: 380px; max-width: calc(100vw - 32px); height: 500px; max-height: 75vh;
      background: rgba(15, 23, 42, 0.88); backdrop-filter: blur(22px) saturate(160%);
      -webkit-backdrop-filter: blur(22px) saturate(160%);
      border: 1px solid rgba(56, 189, 248, 0.3); border-radius: 18px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.6);
      display: none; flex-direction: column; overflow: hidden; color: #f1f5f9;
      font-family: 'Inter', sans-serif;
    }
    #ss-chat-header {
      padding: 14px 16px; background: rgba(30, 41, 59, 0.85);
      border-bottom: 1px solid rgba(148, 163, 184, 0.16);
      display: flex; justify-content: space-between; align-items: center;
    }
    #ss-chat-header h4 { margin: 0; font-size: 14px; font-weight: 700; color: #38bdf8; }
    #ss-chat-header small { font-size: 11px; color: #94a3b8; }
    #ss-chat-messages {
      flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px;
    }
    .ss-msg {
      padding: 10px 13px; border-radius: 12px; font-size: 13px; line-height: 1.45; max-width: 86%;
      white-space: pre-wrap;
    }
    .ss-msg.user { align-self: flex-end; background: #0284c7; color: #fff; }
    .ss-msg.bot { align-self: flex-start; background: rgba(30, 41, 59, 0.9); border: 1px solid rgba(148, 163, 184, 0.18); color: #e2e8f0; }
    #ss-chat-input-row {
      display: flex; gap: 8px; padding: 12px; background: rgba(15, 23, 42, 0.95);
      border-top: 1px solid rgba(148, 163, 184, 0.16);
    }
    #ss-chat-input {
      flex: 1; background: rgba(30, 41, 59, 0.9); color: #f1f5f9;
      border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 10px; padding: 8px 12px; font-size: 13px;
    }
    .ss-btn {
      background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3);
      border-radius: 10px; padding: 8px 11px; cursor: pointer; font-size: 14px;
    }
    .ss-btn.active { background: #ef4444; color: #fff; border-color: #ef4444; }
  `;
  document.head.appendChild(style);

  const fab = document.createElement("button");
  fab.id = "ss-chat-fab";
  fab.title = "SmartSpare AI Voice & Chat Assistant";
  fab.innerHTML = '<span style="font-family:\'Plus Jakarta Sans\',\'Inter\',sans-serif;font-weight:800;font-size:13px;letter-spacing:0.03em;">AI</span>';
  fab.style.background = "linear-gradient(135deg, #ffffff, #e0f2fe)";
  fab.style.border = "2px solid #7dd3fc";
  fab.style.color = "#0369a1";
  fab.style.boxShadow = "0 8px 24px rgba(2, 132, 199, 0.22)";
  document.body.appendChild(fab);

  const panel = document.createElement("div");
  panel.id = "ss-chat-panel";
  panel.innerHTML = `
    <div id="ss-chat-header">
      <div>
        <h4>SmartSpare AI Assistant</h4>
        <small>Gemini + Live SQLite Inventory</small>
      </div>
      <div style="display:flex;gap:6px;align-items:center;">
        <button id="ss-tts-toggle" class="ss-btn" title="Toggle Voice Reply">🔊</button>
        <button id="ss-chat-close" class="ss-btn" title="Close">✕</button>
      </div>
    </div>
    <div id="ss-chat-messages">
      <div class="ss-msg bot">Hi! Ask me about spare parts stock, BRG-204 urgent orders, demand forecasts, or supplier lead times. You can also use the mic 🎤!</div>
    </div>
    <div id="ss-chat-input-row">
      <button id="ss-mic-btn" class="ss-btn" title="Voice Input">🎤</button>
      <input id="ss-chat-input" type="text" placeholder="Ask SmartSpare AI..." />
      <button id="ss-send-btn" class="ss-btn">➤</button>
    </div>
  `;
  document.body.appendChild(panel);

  let ttsEnabled = true;
  const msgs = document.getElementById("ss-chat-messages");
  const input = document.getElementById("ss-chat-input");
  const ttsBtn = document.getElementById("ss-tts-toggle");

  fab.onclick = () => { panel.style.display = panel.style.display === "flex" ? "none" : "flex"; };
  document.getElementById("ss-chat-close").onclick = () => { panel.style.display = "none"; };
  ttsBtn.onclick = () => {
    ttsEnabled = !ttsEnabled;
    ttsBtn.textContent = ttsEnabled ? "🔊" : "🔇";
  };

  function addMsg(text, cls) {
    const d = document.createElement("div");
    d.className = "ss-msg " + cls;
    d.textContent = text;
    msgs.appendChild(d);
    msgs.scrollTop = msgs.scrollHeight;
  }

  async function sendMessage() {
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    addMsg(text, "user");
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text })
      });
      const data = await res.json();
      const reply = data.reply || data.error || "No response.";
      addMsg(reply, "bot");
      if (ttsEnabled && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utt = new SpeechSynthesisUtterance(reply.slice(0, 300));
        utt.rate = 1.05;
        window.speechSynthesis.speak(utt);
      }
    } catch (e) {
      addMsg("Error reaching AI assistant.", "bot");
    }
  }

  document.getElementById("ss-send-btn").onclick = sendMessage;
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") sendMessage(); });

  const micBtn = document.getElementById("ss-mic-btn");
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRec) {
    const rec = new SpeechRec();
    rec.lang = "en-US";
    micBtn.onclick = () => {
      micBtn.classList.add("active");
      rec.start();
    };
    rec.onresult = (e) => {
      micBtn.classList.remove("active");
      input.value = e.results[0][0].transcript;
      sendMessage();
    };
    rec.onerror = () => micBtn.classList.remove("active");
    rec.onend = () => micBtn.classList.remove("active");
  } else {
    micBtn.style.display = "none";
  }
})();
