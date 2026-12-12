import requests
import random
import time

# --- Telegram Configuration ---
TELEGRAM_TOKEN = "9136200008:AAEgPpGhHCKYkBIklT-nwkKcgv4XVmf4cMU"   # Replace with your BotFather token
TELEGRAM_CHAT_ID = "7264079232"      # Replace with your channel username or chat ID (e.g., "@pulsealphabot_channel")

API_URL = "http://127.0.0.1:8000/api/signals"

def send_telegram_alert(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        response = requests.post(url, json=payload)
        if response.status_code == 200:
            print("✅ Telegram signal broadcasted successfully!")
        else:
            print(f"⚠️ Failed to send Telegram alert: {response.text}")
    except Exception as e:
        print(f"❌ Error connecting to Telegram API: {e}")

def parse_confidence(val):
    return float(str(val).replace("%", "").strip())

def broadcast_loop():
    print("PULSEALPHA Telegram Signal Broadcaster Initialized...")
    while True:
        try:
            print("Checking /api/signals...")
            res = requests.get(API_URL, timeout=5)
            print(f"API status: {res.status_code}")
            data = res.json()

            signals_list = data.get("signals") or data.get("active_signals") or []
            if signals_list:
                sig = max(signals_list, key=lambda x: parse_confidence(x.get("confidence", 0)))
                conf_num = parse_confidence(sig.get("confidence", 0))
                conf_display = f"{conf_num:g}%"
                target_val = sig.get("target", sig.get("target_price", 0))
                strategy_val = sig.get("setup", sig.get("strategy", "N/A"))

                message = (
                    f"🚨 *PULSEALPHA AI SIGNAL ALERT* ⚡\n\n"
                    f"🔹 *Asset:* `{sig['symbol']}`\n"
                    f"📊 *Strategy:* {strategy_val}\n"
                    f"⚡ *Action:* *{sig['action']}*\n"
                    f"🎯 *Confidence Score:* `{conf_display}`\n"
                    f"💰 *Target Price:* `${target_val:,}`\n\n"
                    f"📈 *Terminal:* [Access Live Platform](http://127.0.0.1:8000)"
                )

                send_telegram_alert(message)
            else:
                print("No signals returned yet.")
        except Exception as e:
            print(f"Server check waiting... ({e})")

        time.sleep(600)
if __name__ == "__main__":
    broadcast_loop()