import difflib
import random
import re

from Abg.chat_status import adminsOnly

from pymongo import MongoClient
from pyrogram import Client, filters
from pyrogram.enums import ChatAction
from pyrogram.types import InlineKeyboardMarkup, Message

from config import MONGO_URL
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


async def send_reply(message, found):
    reply, check = found
    try:
        if check == "sticker":
            await message.reply_sticker(reply)
        else:
            await message.reply_text(reply)
    except Exception as e:
        print(f"Reply error: {e}")


def learn(message):
    """Sirf reply se seekho: purana message -> uska jawab"""
    old = message.reply_to_message
    if not old:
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

    if message.sticker:
        found = find_reply(message.sticker.file_unique_id, is_sticker=True)
    else:
        found = find_reply(re.sub(re.escape(mention), "", text, flags=re.I))
    if not found and direct:
        found = random.choice(FALLBACK), "none"
    if found:
        await client.send_chat_action(message.chat.id, ChatAction.TYPING)
        await send_reply(message, found)


@NoxxBot.on_message(
    filters.private & (filters.text | filters.sticker) & ~filters.bot, group=5
)
async def chatbot_private(client: Client, message: Message):
    """Private mein hamesha jawab do"""
    if message.text and message.text.startswith(("!", "/", "?", "@", "#")):
        return
    await client.send_chat_action(message.chat.id, ChatAction.TYPING)
    if message.sticker:
        found = find_reply(message.sticker.file_unique_id, is_sticker=True)
    else:
        found = find_reply(message.text)
    await send_reply(message, found or (random.choice(FALLBACK), "none"))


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
