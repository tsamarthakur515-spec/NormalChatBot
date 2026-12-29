import asyncio
import difflib
import html
import os
import random
import re
import time
from collections import defaultdict, deque

import requests

from Abg.chat_status import adminsOnly

from pymongo import MongoClient
from pyrogram import Client, filters
from pyrogram.enums import ChatAction, ParseMode
from pyrogram.types import InlineKeyboardMarkup, Message

from config import MONGO_URL, OWNER_ID
from NoxxNetwork import NoxxBot
from NoxxNetwork.modules.helpers import CHATBOT_ON, is_admins

mongo = MongoClient(MONGO_URL)
chatai = mongo["Word"]["WordDb"]
vick = mongo["VickDb"]["Vick"]

# Aam messages ke fixed reply. Apne hisaab se badlo ya jodo.
BASIC = [
    (("hi", "hii", "hello", "hlo", "helo", "hey"), ["Hello ji 👋", "Hii, kaise ho?"]),
    (("kaise ho", "kaisa ho", "kaisi ho", "how are you"), ["Main mast, tum batao?", "Badhiya hoon, tum sunao"]),
    (("mast", "badhiya", "thik", "theek", "fine"), ["Ye to achhi baat hai 😊", "Badhiya!"]),
    (("kya", "kya hua"), ["Kuch nahi, tum batao"]),
    (("kya kar rahe ho", "kya kar rahi ho", "kya kr rhe ho", "kya kr rhi ho"), ["Tumse baat kar rahi hoon 😄"]),
    (("good morning", "gm"), ["Good morning ☀️"]),
    (("good night", "gn"), ["Good night 🌙"]),
    (("bye", "by"), ["Bye, phir milte hain 👋"]),
]

# Jab jawab pata na ho
FALLBACK = ["Hmm 🤔", "Achha, aur batao", "Samjhi nahi, thoda aur batao na"]

# Ye words kisi bhi group mein likhoge to bot HAMESHA reply karega
# (mention/reply ki zaroorat nahi, random chance bhi skip ho jaata hai)
GREETING_WORDS = {
    "hi", "hii", "hiii", "hello", "helo", "hlo", "hey", "heyy",
    "namaste", "namaskar", "yo", "oye",
}

# Baaki normal messages par bot kitni baar (bina mention/reply ke) khud se
# baat mein kood jaayega — chaaho to yahi 2 number badal do
AMBIENT_TEXT_CHANCE = 0.15
AMBIENT_STICKER_CHANCE = 0.05


@NoxxBot.on_cmd("chatbot", group_only=True)
@adminsOnly("can_delete_messages")
async def chaton_(_, m: Message):
    await m.reply_text(
        f"ᴄʜᴀᴛ: {m.chat.title}\n**ᴄʜᴏᴏsᴇ ᴀɴ ᴏᴩᴛɪᴏɴ ᴛᴏ ᴇɴᴀʙʟᴇ/ᴅɪsᴀʙʟᴇ ᴄʜᴀᴛʙᴏᴛ.**",
        reply_markup=InlineKeyboardMarkup(CHATBOT_ON),
    )
    return


AI_KEY = os.getenv("GEMINI_API_KEY")
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.5-flash-lite")
AI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
# Fast model pehle; fail ho to agla
AI_MODELS = list(dict.fromkeys([
    AI_MODEL,
    "gemini-3.1-flash-lite",
    "gemma-4-26b-a4b-it",
    "gemma-4-31b-it",
]))
cooldown = {}  # fail hua model 60 sec tak skip
history = defaultdict(lambda: deque(maxlen=8))  # har chat ki pichhli baatein


ai_error = ""  # /aitest isse dikhata hai


def ask_ai(chat_id, bot_name, text):
    global ai_error
    if not AI_KEY:
        ai_error = ".env mein GEMINI_API_KEY nahi hai"
        print(f"AI error: {ai_error}")
        return None
    system = (
        f"Tum {bot_name} ho, Telegram par ek friendly AI chat bot, ladki ke andaaz mein baat karti ho. "
        "User ki bhasha mein (aam taur par Hinglish) 1-2 chhoti line mein seedha jawab do. "
        "Gaali ya adult baatein nahi. Koi pooche ki tum insaan ho ya bot, to sach batao ki AI bot ho."
    )
    user = {"role": "user", "content": text}
    messages = [{"role": "system", "content": system}, *history[chat_id], user]
    ready = [m for m in AI_MODELS if cooldown.get(m, 0) < time.time()]
    for model in ready or AI_MODELS[:1]:
        body = {"model": model, "messages": messages}
        if model in ("gemini-helium", "gemini-4-hydrogen"):
            body["reasoning_effort"] = "low"  # chat mein jaldi jawab
        try:
            r = requests.post(
                AI_URL,
                headers={"Authorization": f"Bearer {AI_KEY}"},
                json=body,
                timeout=8,
            )
            if not r.ok:
                ai_error = f"{model} {r.status_code}: {r.text.replace(AI_KEY, '***')[:300]}"
                print(f"AI error {ai_error}")
                cooldown[model] = time.time() + 60
                continue
            reply = r.json()["choices"][0]["message"]["content"]
            reply = re.sub(r"<thought>.*?</thought>", "", reply, flags=re.S).strip()[:4000]
        except Exception as e:
            ai_error = f"{model}: {str(e).replace(AI_KEY, '***')[:300]}"
            print(f"AI error: {ai_error}")
            cooldown[model] = time.time() + 60
            continue
        if reply:
            print(f"AI model: {model}")
            history[chat_id].extend([user, {"role": "assistant", "content": reply}])
            return reply
    return None


async def get_reply(client, message, text):
    """Pehle AI se, fail ho to database wala jawab"""
    if message.sticker:
        return find_reply(message.sticker.file_unique_id, is_sticker=True)
    if not text:
        return None
    await client.send_chat_action(message.chat.id, ChatAction.TYPING)
    reply = await asyncio.to_thread(ask_ai, message.chat.id, client.me.first_name, text)
    if reply:
        return reply, "none"
    return find_reply(text)


def clean(text):
    return " ".join(text.lower().split()).strip(" .,!?")


def find_reply(word, is_sticker=False):
    """Milta-julta reply do, na mile to None"""
    if is_sticker:
        matches = list(chatai.find({"word": word}))
    else:
        key = clean(word)
        if not key:
            return None
        for words, replies in BASIC:
            if key in words:
                return random.choice(replies), "none"
        pattern = rf"^\s*{re.escape(key)}[\s.,!?]*$"
        matches = list(chatai.find({"word": {"$regex": pattern, "$options": "i"}}))
        if not matches:
            known = {clean(w): w for w in chatai.distinct("word") if isinstance(w, str)}
            close = difflib.get_close_matches(key, known, n=1, cutoff=0.8)
            if close:
                matches = list(chatai.find({"word": known[close[0]]}))
    if not matches:
        return None
    chosen = random.choice(matches)
    return chosen["text"], chosen.get("check", "none")


async def send_reply(client, message, found):
    reply, check = found
    try:
        if check == "sticker":
            await message.reply_sticker(reply)
        else:
            # ✨ aur baaki sab emoji premium.py premium bana deta hai
            await message.reply_text(
                f"✨ {html.escape(reply, quote=False)} ✨", parse_mode=ParseMode.HTML
            )
    except Exception as e:
        print(f"Reply error: {e}")


def learn(message):
    """Sirf reply se seekho: purana message -> uska jawab"""
    old = message.reply_to_message
    if not old or (old.from_user and old.from_user.is_bot):
        return
    word = old.text or (old.sticker and old.sticker.file_unique_id)
    if message.text:
        text, check = message.text, "none"
    else:
        text, check = message.sticker.file_id, "sticker"
    if not word or word in FALLBACK or word.startswith(("/", "!")) or word == text:
        return
    data = {"word": str(word), "text": str(text), "check": check}
    try:
        if not chatai.find_one(data):
            chatai.insert_one(data)
    except Exception as e:
        print(f"Database error: {e}")


@NoxxBot.on_message(
    (filters.text | filters.sticker | filters.group) & ~filters.private & ~filters.bot, group=4
)
async def chatbot_universal(client: Client, message: Message):
    if not message.text and not message.sticker:
        return
    mention = f"@{client.me.username}".lower()
    text = message.text or ""
    if text.startswith(("!", "/", "?", "#")) or (
        text.startswith("@") and not text.lower().startswith(mention)
    ):
        return

    learn(message)

    if vick.find_one({"chat_id": message.chat.id}):  # chatbot off hai
        return

    old = message.reply_to_message
    if old:
        if not old.from_user or old.from_user.id != client.me.id:
            return
        direct = True
    else:
        is_greeting = clean(text) in GREETING_WORDS
        direct = is_greeting or mention in text.lower() or "bot" in text.lower()
        chance = AMBIENT_STICKER_CHANCE if message.sticker else AMBIENT_TEXT_CHANCE
        if not direct and random.random() > chance:
            return

    prompt = re.sub(re.escape(mention), "", text, flags=re.I).strip()
    found = await get_reply(client, message, prompt or ("hi" if direct else ""))
    if not found and direct:
        found = random.choice(FALLBACK), "none"
    if found:
        await send_reply(client, message, found)


@NoxxBot.on_message(
    filters.private & (filters.text | filters.sticker) & ~filters.bot, group=5
)
async def chatbot_private(client: Client, message: Message):
    """Private mein hamesha jawab do"""
    if message.text and message.text.startswith(("!", "/", "?", "@", "#")):
        return
    found = await get_reply(client, message, message.text or "")
    await send_reply(client, message, found or (random.choice(FALLBACK), "none"))


@NoxxBot.on_message(filters.command("aitest") & filters.user(OWNER_ID))
async def ai_test(client: Client, message: Message):
    """Owner ke liye: AI chal rahi hai ya nahi"""
    reply = await asyncio.to_thread(ask_ai, message.chat.id, client.me.first_name, "hi")
    if reply:
        await message.reply_text(f"✅ AI chal rahi hai: {reply}")
    else:
        await message.reply_text(f"❌ AI nahi chal rahi: {ai_error}")


@NoxxBot.on_cmd("chatstats")
async def chatbot_stats(_, message: Message):
    """Show total learned words"""
    try:
        total_words = chatai.count_documents({})
        text_replies = chatai.count_documents({"check": "none"})
        sticker_replies = chatai.count_documents({"check": "sticker"})
        
        stats_text = f"""
📊 **Universal Chatbot Stats**

🧠 Total Learned Words: `{total_words}`
💬 Text Responses: `{text_replies}`
🎭 Sticker Responses: `{sticker_replies}`

✨ **Learning:** Active everywhere
🌍 **Scope:** Universal (all chats)
        """
        
        await message.reply_text(stats_text)
    except Exception as e:
        await message.reply_text(f"❌ Error: {str(e)}")
