#!/usr/bin/env python3
"""
Telegram Voice Webhook Handler for Tarun
- Receives voice messages via Telegram webhook
- Uses Telegram's built-in transcription
- Replies with text + gTTS voice note
- Deployable on Dokploy as a simple Flask app
"""
import os, sys, json, tempfile, logging
from pathlib import Path
from flask import Flask, request, jsonify

# Load env
def load_env():
    env_path = Path.home() / ".hermes" / ".env"
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, val = line.partition("=")
                    os.environ.setdefault(key.strip(), val.strip())

load_env()

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "5595319916")
PORT = int(os.environ.get("PORT", 8080))

try:
    from gtts import gTTS
except ImportError:
    print("ERROR: gTTS not installed")
    sys.exit(1)

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def send_telegram_message(text: str, chat_id: str = None):
    """Send text message via Telegram Bot API"""
    chat_id = chat_id or TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    
    try:
        import urllib.request
        data = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read()).get("ok", False)
    except Exception as e:
        logger.error(f"send_message failed: {e}")
        return False

def send_telegram_voice(audio_path: str, caption: str = "", chat_id: str = None):
    """Send voice note via Telegram Bot API"""
    chat_id = chat_id or TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVoice"
    
    try:
        import urllib.request
        boundary = "----FormBoundary7MA4YWxkTrZu0gW"
        
        with open(audio_path, "rb") as f:
            audio_data = f.read()
        
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="chat_id"\r\n\r\n'
            f"{chat_id}\r\n"
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="voice"; filename="voice.mp3"\r\n'
            f"Content-Type: audio/mpeg\r\n\r\n"
        ).encode() + audio_data + f"\r\n--{boundary}--\r\n".encode()
        
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}"
        })
        
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read()).get("ok", False)
    except Exception as e:
        logger.error(f"send_voice failed: {e}")
        return False

def generate_voice_reply(text: str, lang: str = "en") -> str:
    """Generate voice reply using gTTS"""
    try:
        # Truncate long text for TTS
        text = text[:500] if len(text) > 500 else text
        tts = gTTS(text=text, lang=lang, slow=False)
        output_path = f"/tmp/voice_reply_{hash(text) % 100000}.mp3"
        tts.save(output_path)
        return output_path
    except Exception as e:
        logger.error(f"gTTS failed: {e}")
        return None

@app.route("/webhook/telegram/voice", methods=["POST"])
def telegram_voice_webhook():
    """Receive voice messages from Telegram"""
    try:
        data = request.get_json()
        logger.info(f"[WEBHOOK] Received update: {json.dumps(data)[:200]}")
        
        # Extract message
        message = data.get("message", {})
        if not message:
            return jsonify({"ok": True})
        
        chat_id = message.get("chat", {}).get("id", TELEGRAM_CHAT_ID)
        
        # Handle voice message
        voice = message.get("voice")
        if voice:
            # Telegram provides transcription for voice messages
            transcription = message.get("voice", {}).get("transcription", "")
            caption = message.get("caption", "")
            
            logger.info(f"[VOICE] Transcription: '{transcription}'")
            
            # Generate response
            if transcription:
                response_text = f"[Voice received]\n\nYou said: {transcription}\n\n(Voice pipeline working! gTTS active.)"
            else:
                response_text = "I received your voice note but couldn't transcribe it. Send me a text message instead."
            
            # Send text reply
            send_telegram_message(response_text, chat_id)
            
            # Generate and send voice reply
            audio_path = generate_voice_reply("Hello! Voice mode is active. How can I help you?", lang="en")
            if audio_path:
                send_telegram_voice(audio_path, chat_id=chat_id)
                os.remove(audio_path)
            
            return jsonify({"ok": True})
        
        # Handle text message
        text = message.get("text", "")
        if text:
            logger.info(f"[TEXT] {text[:100]}")
            
            # Echo with voice
            response_text = f"You said: {text}\n\n(Voice pipeline active — send a voice note to test!)"
            send_telegram_message(response_text, chat_id)
            
            # Voice reply
            audio_path = generate_voice_reply(f"I heard you say: {text}", lang="en")
            if audio_path:
                send_telegram_voice(audio_path, chat_id=chat_id)
                os.remove(audio_path)
            
            return jsonify({"ok": True})
        
        return jsonify({"ok": True})
        
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint"""
    return jsonify({"status": "ok", "service": "telegram-voice-pipeline", "version": "0.1"})

@app.route("/", methods=["GET"])
def index():
    """Root endpoint"""
    return jsonify({
        "service": "Telegram Voice Pipeline",
        "version": "0.1",
        "endpoints": {
            "webhook": "/webhook/telegram/voice",
            "health": "/health"
        }
    })

if __name__ == "__main__":
    logger.info(f"=== Telegram Voice Pipeline v0 ===")
    logger.info(f"Port: {PORT}")
    logger.info(f"Chat ID: {TELEGRAM_CHAT_ID}")
    logger.info(f"Bot token: {'configured' if TELEGRAM_BOT_TOKEN else 'MISSING'}")
    
    # Test gTTS on startup
    try:
        tts = gTTS(text="Voice pipeline ready", lang="en")
        test_path = "/tmp/voice_test.mp3"
        tts.save(test_path)
        os.remove(test_path)
        logger.info("✅ gTTS test passed")
    except Exception as e:
        logger.error(f"❌ gTTS test failed: {e}")
    
    app.run(host="0.0.0.0", port=PORT, debug=False)
