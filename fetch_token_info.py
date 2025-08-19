import requests
import io
import json
import os
from dotenv import load_dotenv
from telegram.ext import ApplicationBuilder, MessageHandler, filters

# ---------------- Env Loader: Local or Render ----------------
if os.path.exists(".env"):
    load_dotenv()  # برای لوکال

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TARGET_CHANNEL = os.environ.get("TARGET_CHANNEL", "@GemsmineEth")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("❌ TELEGRAM_BOT_TOKEN پیدا نشد. در .env (لوکال) یا Environment Variables (Render) تنظیم کنید.")

DEXSCREENER_URL = "https://api.dexscreener.com/latest/dex/tokens/"
MILESTONES_FILE = "milestones.json"
TIMEOUT = 20

BOT_LINKS = {
    "Maestro":   "https://t.me/maestro?start=r-gemfindergemsmin",
    "BitFoot":   "https://t.me/BitFootBot?start=9M6qje",
    "Gmgn":      "https://gmgn.ai/r/minecode",
    "Bonk":      "https://app.telemetry.io/@mkdq5",
    "SolTrading": "https://t.me/SolTradingBot?start=mHZyWUKCo",
    "Mev":       "https://mevx.io/@vER4vFY22BBn",
    "Banana":    "https://t.me/BananaGun_bot?start=ref_Thanos"
}
BOT_ORDER = ["Maestro", "BitFoot", "Gmgn", "Bonk", "SolTrading", "Mev", "Banana"]

# ---------------- Helpers ----------------
def safe_float(val, default=0.0):
    try:
        f = float(val)
        return f if f == f else default
    except (ValueError, TypeError):
        return default

def format_links():
    return " | ".join(f"[{key}]({BOT_LINKS[key]})" for key in BOT_ORDER if key in BOT_LINKS)

def format_social_links(info):
    socials = info.get("socials", [])
    links = []
    for s in socials:
        stype = s.get("type", "").lower()
        url = s.get("url")
        if not url:
            continue
        if "twitter" in stype or "x.com" in url:
            links.append(f"[Twitter(X)]({url})")
        elif "website" in stype:
            links.append(f"[Website]({url})")
        elif "telegram" in stype:
            links.append(f"[Telegram]({url})")
        elif "discord" in stype:
            links.append(f"[Discord]({url})")
    return " | ".join(links)

# ---------------- Token data ----------------
def get_token_data(token_address):
    try:
        r = requests.get(DEXSCREENER_URL + token_address, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.exceptions.Timeout:
        print("❌ DexScreener request timed out.")
        return None
    except requests.exceptions.RequestException as e:
        print(f"❌ DexScreener request failed: {e}")
        return None

    data = r.json()
    if not data.get("pairs"):
        return None

    pair = data["pairs"][0]
    fdv = safe_float(pair.get("fdv"), 1)
    info = pair.get("info", {})

    return {
        "name": pair.get("baseToken", {}).get("name", "Unknown"),
        "symbol": pair.get("baseToken", {}).get("symbol", "???"),
        "price": safe_float(pair.get("priceUsd"), 0),
        "mc": fdv if fdv > 0 else 1,
        "liquidity": safe_float(pair.get("liquidity", {}).get("usd"), 0),
        "volume": safe_float(pair.get("volume", {}).get("h24"), 0),
        "chart": pair.get("url", ""),
        "contract": pair.get("baseToken", {}).get("address", token_address),
        "social_links": info
    }

# ---------------- Caption builder ----------------
def format_caption(token):
    social_line = format_social_links(token["social_links"])
    has_social = bool(social_line)

    cap = (
        f"*{token['name']}* ({token['symbol']})\n"
        f"💲Price: ${token['price']:,.4f}\n"
        f"💹MC: ${token['mc']:,.0f}\n"
        f"💧Liquidity: ${token['liquidity']:,.0f}\n"
        f"📊Volume(24h): ${token['volume']:,.0f}\n"
        f"[📈 Chart Link]({token['chart']})\n"
        f"`{token['contract']}`\n"
    )
    if has_social:
        cap += "\n" + social_line + "\n"

    cap += "\n_This is not financial advice_\n" + format_links()
    return cap

# ---------------- Milestone persistence ----------------
def load_milestones():
    if not os.path.exists(MILESTONES_FILE):
        return {}
    try:
        with open(MILESTONES_FILE, "r") as f:
            return json.load(f)
    except:
        return {}

def save_milestones(data):
    with open(MILESTONES_FILE, "w") as f:
        json.dump(data, f, indent=2)

def ensure_entry(milestones, contract, base_mc, msg_id):
    entry = milestones.get(contract, {})
    entry.setdefault("base_marketcap", base_mc)
    entry.setdefault("last_multiple", 1)
    entry.setdefault("root_message_id", msg_id)
    entry.setdefault("last_reply_id", msg_id)
    milestones[contract] = entry
    return milestones

# ---------------- Milestone check ----------------
async def check_and_post_milestone(context, token, mc, contract):
    milestones = load_milestones()
    entry = milestones.get(contract)
    if not entry:
        return

    base_mc = entry.get("base_marketcap", mc)
    last_multiple = entry.get("last_multiple", 1)
    current_multiple = int(mc / base_mc)

    if current_multiple > last_multiple:
        for m in range(last_multiple + 1, current_multiple + 1):
            prev_mc = base_mc * (m - 1)
            new_mc = base_mc * m
            text = f"🎯 {m}x — ${prev_mc:,.0f} → ${new_mc:,.0f} MC"
            reply_to = entry.get("last_reply_id") if m > 2 else entry.get("root_message_id")
            reply_to = reply_to if isinstance(reply_to, int) and reply_to > 0 else None
            sent = await context.bot.send_message(
                chat_id=TARGET_CHANNEL,
                text=text,
                reply_to_message_id=reply_to
            )
            entry["last_reply_id"] = sent.message_id
            entry["last_multiple"] = m
        milestones[contract] = entry
        save_milestones(milestones)

# ---------------- Main handler ----------------
async def handle_message(update, context):
    contract = update.message.text.strip()
    token = get_token_data(contract)
    if token:
        chart_url = f"{token['chart']}?embed=1&theme=light&interval=1m"
        chart_image_url = f"https://image.thum.io/get/width/1200/png/{chart_url}"
        try:
            img_bytes = requests.get(chart_image_url, timeout=TIMEOUT).content
        except requests.exceptions.Timeout:
            await update.message.reply_text("❌ Image fetch timed out.")
            return
        except Exception as e:
            await update.message.reply_text(f"❌ Error downloading chart image: {e}")
            return

        caption = format_caption(token)
        sent = await context.bot.send_photo(
            chat_id=TARGET_CHANNEL,
            photo=io.BytesIO(img_bytes),
            caption=caption,
            parse_mode="Markdown"
        )
        milestones = ensure_entry(load_milestones(), contract, token["mc"], sent.message_id)
        save_milestones(milestones)
        await check_and_post_milestone(context, token, token["mc"], contract)
    else:
        await update.message.reply_text("❌ Token not found, API error, or timed out.")

# ---------------- Run ----------------
if __name__ == "__main__":
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("🚀 Bot running with TIMEOUT handling...")
    app.run_polling()
