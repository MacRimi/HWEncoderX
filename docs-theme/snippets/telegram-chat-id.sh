python3 - <<'PY'
import getpass
import json
from urllib.request import urlopen

token = getpass.getpass("Bot token: ").strip()
with urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as response:
    updates = json.load(response)["result"]

for update in updates:
    message = update.get("message") or update.get("channel_post")
    if message:
        chat = message["chat"]
        print(chat.get("title") or chat.get("first_name"), chat["id"])
PY
