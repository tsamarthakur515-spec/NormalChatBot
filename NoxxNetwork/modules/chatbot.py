import asyncio
import difflib
import html
import os
import random
import re
from collections import defaultdict, deque

import requests

from Abg.chat_status import adminsOnly

from pymongo import MongoClient
from pyrogram import Client, filters, raw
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
    try:
        r = requests.post(
            AI_URL,
            headers={"Authorization": f"Bearer {AI_KEY}"},
            json={"model": AI_MODEL, "messages": messages},
            timeout=20,
        )
        if not r.ok:
            ai_error = f"{r.status_code}: {r.text.replace(AI_KEY, '***')[:300]}"
            print(f"AI error {ai_error}")
            return None
        reply = r.json()["choices"][0]["message"]["content"].strip()[:4000]
    except Exception as e:
        ai_error = str(e).replace(AI_KEY, "***")[:300]
        print(f"AI error: {ai_error}")
        return None
    history[chat_id].extend([user, {"role": "assistant", "content": reply}])
    return reply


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


# Premium emoji (bot banane wale account par Telegram Premium hona chahiye)
EMOJI_IDS = [
    6082469183503736882, 6127636064610818291, 6127558265573218459,
    6124898345082165755, 6125098305874564832, 6001132493011425597,
    5999210495146465994, 6001440193058444284, 6188064678212542669,
    6188336446563163730, 6185736462340728127, 6188103955688464639,
    6188228612819264280, 5332267366170509178, 5332494191983343659,
    5332685571431087199, 5332515525085902958, 5332377768304854217,
    5332524248164482138, 5332296309955115860, 6196965512602197583,
    4961069594933462845, 4960867396463101281, 4961114511701444225,
    4961108850934548043, 4960937464559568833, 4961094626002864696,
    4963259156376061574, 4963272732767684548, 4965721555616139163,
    6294218338281200326, 6278506484624002950, 6278276115463147405,
    6278362482960502283, 6278430034206134215, 6278055796525765066,
    6264785189394717307, 6267000941547885720, 6267229004311303657,
    6267152480878990865, 6266764202950530136, 6267172559851099903,
    6264699552041801361, 6264999216205010371, 6262503586802962514,
    6262782261460996031, 6264933881162501887, 6264635724532813582,
    6262518748037516781, 6111451584162435400, 6116050927200769477,
    6115924758241481738, 5422852070438895301, 5422802171508850526,
    5424632072390078052, 5424966508608517502, 5422585039437197830,
    5422810409256126902, 5422728328136129501, 5422716078889401699,
    5323778036892468288, 5422808841593061325, 5422646693692736744,
    5323266338783787640, 5332791446669917319, 5424907822175383816,
    5422756631970610806, 6082321071556532762, 6080003258095508216,
    6082126311969530629, 6082408856393099293, 6082494077134183678,
    6246840824621959998, 6246790062403489262, 6246713289863073132,
    6249272699529465360,
]
premium_emojis = []


async def load_emojis(client):
    """Har ID ka asli emoji Telegram se ek baar mangwao"""
    if premium_emojis:
        return premium_emojis
    try:
        docs = await client.invoke(
            raw.functions.messages.GetCustomEmojiDocuments(document_id=EMOJI_IDS)
        )
        for doc in docs:
            for attr in getattr(doc, "attributes", []):
                alt = getattr(attr, "alt", None)
                if alt:
                    premium_emojis.append(f"<emoji id={doc.id}>{alt}</emoji>")
                    break
    except Exception as e:
        print(f"Emoji error: {e}")
    return premium_emojis


async def send_reply(client, message, found):
    reply, check = found
    try:
        if check == "sticker":
            await message.reply_sticker(reply)
            return
        emojis = await load_emojis(client)
        if emojis:
            try:
                first, last = random.choice(emojis), random.choice(emojis)
                await message.reply_text(
                    f"{first} {html.escape(reply, quote=False)} {last}",
                    parse_mode=ParseMode.HTML,
                )
                return
            except Exception as e:
                print(f"Emoji error: {e}")
        await message.reply_text(reply)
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
        direct = mention in text.lower() or "bot" in text.lower()
        chance = 0.05 if message.sticker else 0.10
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
