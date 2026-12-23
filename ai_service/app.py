import os
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv, find_dotenv
from router import get_intent
from agents import AINotConfigured, get_ai_response, is_configured

load_dotenv(find_dotenv())
app = Flask(__name__)

from seller.api import bp as seller_bp  # noqa: E402  (AI Seller Assistant, #107)
app.register_blueprint(seller_bp)
CORS(app)

# Check if Key is loaded on startup
print(f"--- 🔑 AI Key Check: {'Loaded' if os.getenv('GROQ_API_KEY') else 'MISSING'} ---")

from collections import OrderedDict, deque
from threading import Lock

# Per-session chat memory (issue #6). Each session keeps its last
# MAX_HISTORY_MESSAGES messages; at most MAX_SESSIONS sessions are kept (LRU).
MAX_HISTORY_MESSAGES = int(os.getenv("CHAT_MAX_HISTORY", "10"))
MAX_SESSIONS = int(os.getenv("CHAT_MAX_SESSIONS", "1000"))
chat_memory = OrderedDict()
_memory_lock = Lock()


def get_history(session_id):
    if not session_id:
        return []
    with _memory_lock:
        if session_id in chat_memory:
            chat_memory.move_to_end(session_id)
            return list(chat_memory[session_id])
    return []


def save_turn(session_id, user_msg, response):
    if not session_id:
        return
    with _memory_lock:
        history = chat_memory.get(session_id)
        if history is None:
            history = chat_memory[session_id] = deque(maxlen=MAX_HISTORY_MESSAGES)
        chat_memory.move_to_end(session_id)
        history.append({"role": "user", "content": user_msg})
        history.append({"role": "assistant", "content": response})
        while len(chat_memory) > MAX_SESSIONS:
            chat_memory.popitem(last=False)

@app.route('/chat', methods=['POST'])
def chat():
    if not is_configured():
        return jsonify({"reply": "AI not configured", "error": "GROQ_API_KEY is not set"}), 503
    data = request.json
    user_msg = data.get("message", "")
    inventory = data.get("inventory", "No inventory available.")
    session_id = data.get("session_id")
    
    # --- DB CHECK ---
    # This prints the data Django fetched from the database
    print(f"\n📦 DB DATA RECEIVED: {inventory[:200]}...") 
    
    intent = get_intent(user_msg)
    
    # --- INTENT CHECK ---
    print(f"🎯 DETECTED INTENT: {intent}")

    history_str = "\n".join([f"{m['role']}: {m['content']}" for m in get_history(session_id)])
    
    try:
        response = get_ai_response(user_msg, intent, inventory, history_str)
        
        save_turn(session_id, user_msg, response)
        
        return jsonify({"reply": response, "intent": intent})
    
    except AINotConfigured as e:
        return jsonify({"reply": "AI not configured", "error": str(e)}), 503
    except Exception as e:
        print(f"❌ ERROR: {str(e)}")
        return jsonify({"reply": "I'm having a brain freeze!", "error": str(e)}), 500

if __name__ == "__main__":
    # Using 0.0.0.0 makes it listen on all local addresses
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5001")),
        debug=os.getenv("FLASK_DEBUG", "False").strip().lower() in ("1", "true", "yes", "on"),
    )