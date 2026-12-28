import html
import random
import re
import time
from collections import defaultdict, deque
from contextvars import ContextVar
from datetime import datetime, timedelta

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatMembersFilter, MessageEntityType, ParseMode
from pyrogram.types import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Message

from NoxxNetwork import NoxxBot
from NoxxNetwork.database import vickdb

settings_db = vickdb["VickDb"]["Manage"]
warns_db = vickdb["VickDb"]["Warns"]

PREFIX = ["/", "!"]
ADMINS = (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
LOCKS = ("link", "forward", "sticker", "media")
WARN_LIMIT = 3
ABUSE_MUTE_MIN = 10  # gali pe kitne minute mute

DEFAULT_TEXT = {
    "welcome": "👋 Welcome {name}! {chat} mein swagat hai.",
    "goodbye": "🚶 {name} ne {chat} chhod diya.",
}

# Gali list: zaroorat ho to yahan words jodo/hatao
ABUSE_WORDS = [
    "madarchod", "behenchod", "bhenchod", "bhosdike", "bhosdi", "bsdk", "mc", "bc",
    "chutiya", "chutiye", "gandu", "gaandu", "lodu", "lauda", "lavda", "randi", "harami",
    "fuck", "fucking", "fucker", "motherfucker", "bitch", "asshole", "bastard",
    "मादरचोद", "बहनचोद", "भोसडीके", "चूतिया", "गांडू", "रंडी",
]
# repeat wale akshar bhi pakde (chutiyaaa), par poore word hi match ho
ABUSE = re.compile(
    r"(?<!\w)(?:" + "|".join("".join(re.escape(c) + "+" for c in w) for w in ABUSE_WORDS) + r")(?!\w)",
    re.I,
)

_settings = {}  # chat_id -> settings (har message pe DB na chhedna pade)
_admins = {}  # chat_id -> (time, admin ids)
_flood = defaultdict(deque)

# welcome pe quote nahi: sirf us waqt blockquote hata do, baaki jagah quote rahega
_no_quote = ContextVar("no_quote", default=False)
_parse = NoxxBot.parser.parse


async def parse_maybe_without_quote(*args, **kwargs):
    result = await _parse(*args, **kwargs)
    if _no_quote.get() and result.get("entities"):
        kept = [e for e in result["entities"] if type(e).__name__ != "MessageEntityBlockquote"]
        result = {**result, "entities": kept or None}
    return result


NoxxBot.parser.parse = parse_maybe_without_quote


def get_settings(chat_id):
    if chat_id not in _settings:
        _settings[chat_id] = settings_db.find_one({"_id": chat_id}) or {}
    return _settings[chat_id]


def save(chat_id, key, value):
    get_settings(chat_id)[key] = value
    settings_db.update_one({"_id": chat_id}, {"$set": {key: value}}, upsert=True)


def arg(m):
    parts = (m.text or "").split(None, 1)
    return parts[1].strip() if len(parts) > 1 else ""


def is_anon_admin(m):
    return bool(m.sender_chat and m.sender_chat.id == m.chat.id)


async def has_right(client, m, right):
    if is_anon_admin(m):
        return True
    if not m.from_user:
        return False
    member = await client.get_chat_member(m.chat.id, m.from_user.id)
    if member.status == ChatMemberStatus.OWNER:
        return True
    return member.status in ADMINS and bool(getattr(member.privileges, right, False))


async def get_target(client, m):
    """Reply wala user, ya command ke baad diya @username / ID"""
    reply = m.reply_to_message
    if reply and reply.from_user:
        return reply.from_user
    words = arg(m).split()
    if not words:
        return None
    who = int(words[0]) if words[0].lstrip("-").isdigit() else words[0]
    return await client.get_users(who)


async def get_victim(client, m):
    """Target laao; admin ya khud bot pe action mat lo"""
    user = await get_target(client, m)
    if not user:
        await m.reply_text("Kisi ke message pe reply karo, ya @username / ID do.")
        return None
    if user.id == client.me.id:
        await m.reply_text("Main khud pe ye nahi kar sakti 😅")
        return None
    try:
        status = (await client.get_chat_member(m.chat.id, user.id)).status
    except Exception:
        status = None  # group mein nahi hai
    if status in ADMINS:
        await m.reply_text("Admin pe action nahi le sakti.")
        return None
    return user


def admin_cmd(names, right):
    def wrap(func):
        @NoxxBot.on_message(filters.command(names, PREFIX) & filters.group)
        async def handler(client, m: Message):
            try:
                if not await has_right(client, m, right):
                    return await m.reply_text("❌ Tumhare paas iski admin permission nahi hai.")
                await func(client, m)
            except Exception as e:
                await m.reply_text(f"❌ Nahi ho paya. Bot ko admin banao aur permission do.\n{e}")

        return func

    return wrap


# ---------- Ban / kick / mute / warn ----------
@admin_cmd("ban", "can_restrict_members")
async def ban(client, m):
    if user := await get_victim(client, m):
        await client.ban_chat_member(m.chat.id, user.id)
        await m.reply_text(f"🔨 {user.mention} ban ho gaya.")


@admin_cmd("unban", "can_restrict_members")
async def unban(client, m):
    if user := await get_target(client, m):
        await client.unban_chat_member(m.chat.id, user.id)
        await m.reply_text(f"✅ {user.mention} unban ho gaya.")


@admin_cmd("kick", "can_restrict_members")
async def kick(client, m):
    if user := await get_victim(client, m):
        await client.ban_chat_member(m.chat.id, user.id)
        await client.unban_chat_member(m.chat.id, user.id)
        await m.reply_text(f"👢 {user.mention} kick ho gaya.")


@admin_cmd("mute", "can_restrict_members")
async def mute(client, m):
    if user := await get_victim(client, m):
        await client.restrict_chat_member(m.chat.id, user.id, ChatPermissions())
        await m.reply_text(f"🔇 {user.mention} mute ho gaya.")


@admin_cmd("tmute", "can_restrict_members")
async def tmute(client, m):
    """/tmute 10m (reply) ya /tmute @user 2h"""
    found = re.search(r"(?:^|\s)(\d+)([mhd])(?:\s|$)", arg(m))
    if not found:
        return await m.reply_text("Aise likho: /tmute 10m  (m, h ya d)")
    if user := await get_victim(client, m):
        unit = {"m": "minutes", "h": "hours", "d": "days"}[found[2]]
        until = datetime.now() + timedelta(**{unit: int(found[1])})
        await client.restrict_chat_member(m.chat.id, user.id, ChatPermissions(), until_date=until)
        await m.reply_text(f"🔇 {user.mention} {found[1]}{found[2]} ke liye mute.")


@admin_cmd("unmute", "can_restrict_members")
async def unmute(client, m):
    if user := await get_target(client, m):
        chat = await client.get_chat(m.chat.id)
        await client.restrict_chat_member(m.chat.id, user.id, chat.permissions)
        await m.reply_text(f"🔊 {user.mention} unmute ho gaya.")


@admin_cmd("warn", "can_restrict_members")
async def warn(client, m):
    if user := await get_victim(client, m):
        key = {"_id": f"{m.chat.id}:{user.id}"}
        warns_db.update_one(key, {"$inc": {"n": 1}}, upsert=True)
        n = warns_db.find_one(key)["n"]
        if n < WARN_LIMIT:
            return await m.reply_text(f"⚠️ {user.mention} ko warning {n}/{WARN_LIMIT}.")
        await client.ban_chat_member(m.chat.id, user.id)
        warns_db.delete_one(key)
        await m.reply_text(f"🔨 {user.mention} {WARN_LIMIT} warnings pe ban.")


@admin_cmd("warns", "can_restrict_members")
async def warns(client, m):
    if user := await get_target(client, m):
        row = warns_db.find_one({"_id": f"{m.chat.id}:{user.id}"}) or {}
        await m.reply_text(f"{user.mention}: {row.get('n', 0)}/{WARN_LIMIT} warnings.")


@admin_cmd("resetwarns", "can_restrict_members")
async def resetwarns(client, m):
    if user := await get_target(client, m):
        warns_db.delete_one({"_id": f"{m.chat.id}:{user.id}"})
        await m.reply_text(f"✅ {user.mention} ki warnings reset.")


# ---------- Pin / delete ----------
@admin_cmd("pin", "can_pin_messages")
async def pin(client, m):
    if not m.reply_to_message:
        return await m.reply_text("Jis message ko pin karna hai, uspe reply karo.")
    await m.reply_to_message.pin()


@admin_cmd("unpin", "can_pin_messages")
async def unpin(client, m):
    if not m.reply_to_message:
        return await m.reply_text("Pinned message pe reply karo.")
    await m.reply_to_message.unpin()


@admin_cmd("del", "can_delete_messages")
async def delete(client, m):
    if m.reply_to_message:
        await m.reply_to_message.delete()
        await m.delete()


@admin_cmd("purge", "can_delete_messages")
async def purge(client, m):
    if not m.reply_to_message:
        return await m.reply_text("Jahan se saaf karna hai, us message pe reply karo.")
    ids = list(range(m.reply_to_message.id, m.id + 1))
    if len(ids) > 1000:
        return await m.reply_text("Ek baar mein 1000 messages tak hi.")
    for i in range(0, len(ids), 100):
        await client.delete_messages(m.chat.id, ids[i : i + 100])


# ---------- Protection settings ----------
@admin_cmd(["lock", "unlock"], "can_delete_messages")
async def lock(client, m):
    what = arg(m).lower()
    if what not in LOCKS:
        return await m.reply_text(f"Options: {', '.join(LOCKS)}")
    on = m.command[0].lower() == "lock"
    locked = set(get_settings(m.chat.id).get("locks", []))
    locked.add(what) if on else locked.discard(what)
    save(m.chat.id, "locks", sorted(locked))
    await m.reply_text(f"{'🔒' if on else '🔓'} {what} {'lock' if on else 'unlock'} ho gaya.")


@admin_cmd("locks", "can_delete_messages")
async def locks(client, m):
    await m.reply_text(f"Locked: {', '.join(get_settings(m.chat.id).get('locks', [])) or 'kuch nahi'}")


@admin_cmd("antiflood", "can_restrict_members")
async def antiflood(client, m):
    value = arg(m).lower()
    if value != "off" and not (value.isdigit() and 3 <= int(value) <= 20):
        return await m.reply_text("Aise likho: /antiflood 5  (3 se 20) ya /antiflood off")
    save(m.chat.id, "flood", 0 if value == "off" else int(value))
    await m.reply_text(f"🌊 Antiflood: {value}")


@admin_cmd(["addbl", "rmbl"], "can_delete_messages")
async def edit_blacklist(client, m):
    word = arg(m).lower()
    if not word:
        return await m.reply_text("Word bhi likho, jaise: /addbl spam")
    words = set(get_settings(m.chat.id).get("blacklist", []))
    words.add(word) if m.command[0].lower() == "addbl" else words.discard(word)
    save(m.chat.id, "blacklist", sorted(words))
    await m.reply_text("✅ Blacklist update ho gayi.")


@admin_cmd("blacklist", "can_delete_messages")
async def show_blacklist(client, m):
    await m.reply_text(f"Blacklist: {', '.join(get_settings(m.chat.id).get('blacklist', [])) or 'khaali'}")


# ---------- Welcome / goodbye (Rose jaisa) ----------
MEDIA = ("photo", "video", "animation", "sticker", "document")
BUTTON = re.compile(r"\[([^\]]+)\]\(buttonurl://(.+?)(:same)?\)")


def to_html(value):
    """Bold, italic, link jaisi formatting bachi rahe"""
    if not value:
        return ""
    return getattr(value, "html", None) or html.escape(value, quote=False)


def make_buttons(text):
    rows = []
    for label, url, same in BUTTON.findall(text):
        url = html.unescape(url.strip())
        if "://" not in url:
            url = "https://" + url
        button = InlineKeyboardButton(html.unescape(label), url=url)
        if same and rows:
            rows[-1].append(button)
        else:
            rows.append([button])
    return BUTTON.sub("", text).strip(), InlineKeyboardMarkup(rows) if rows else None


async def fill(client, chat, user, text):
    def esc(value):
        return html.escape(value or "", quote=False)

    mention = f'<a href="tg://user?id={user.id}">{esc(user.first_name) or "dost"}</a>'
    values = {
        "name": mention,
        "mention": mention,
        "first": esc(user.first_name),
        "last": esc(user.last_name),
        "fullname": esc(" ".join(filter(None, [user.first_name, user.last_name]))),
        "username": f"@{user.username}" if user.username else mention,
        "id": str(user.id),
        "chat": esc(chat.title),
        "chatname": esc(chat.title),
    }
    if "{count}" in text:
        values["count"] = str(await client.get_chat_members_count(chat.id))
    return re.sub(r"\{(\w+)\}", lambda found: values.get(found[1], found[0]), text)


async def send_greeting(client, m, user, kind, default=None, cfg=None):
    token = _no_quote.set(kind == "welcome")
    try:
        await _send_greeting(client, m, user, kind, default, cfg)
    finally:
        _no_quote.reset(token)


async def _send_greeting(client, m, user, kind, default, cfg):
    cfg = get_settings(m.chat.id) if cfg is None else cfg
    media = cfg.get(f"{kind}_media")
    text = cfg.get(kind) or ("" if media else default or DEFAULT_TEXT[kind])
    # %%% se alag kiye message mein se koi ek random
    options = [part.strip() for part in text.split("%%%") if part.strip()]
    text, markup = make_buttons(random.choice(options) if options else "")
    text = await fill(client, m.chat, user, text)
    if not media:
        if text:
            await m.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
        return
    send = getattr(m, f"reply_{media['type']}")
    if media["type"] != "sticker":
        await send(media["file_id"], caption=text, parse_mode=ParseMode.HTML, reply_markup=markup)
        return
    await send(media["file_id"], reply_markup=None if text else markup)
    if text:
        await m.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)


@admin_cmd(["setwelcome", "setgoodbye"], "can_change_info")
async def set_text(client, m):
    kind = m.command[0].lower()[3:]
    parts = to_html(m.text or m.caption).split(None, 1)
    text = parts[1].strip() if len(parts) > 1 else ""
    reply = m.reply_to_message
    media = None
    for holder in (reply, m):
        for name in MEDIA:
            item = getattr(holder, name, None)
            if item and not media:
                media = {"type": name, "file_id": item.file_id}
    if reply and not text:
        text = to_html(reply.caption or reply.text)
    if not text and not media:
        return await m.reply_text(
            f"Aise likho: /set{kind} Hi {{name}}!\nYa photo/GIF/sticker pe reply karke /set{kind}"
        )
    new = {kind: text, f"{kind}_media": media}
    # pehle preview: galat ho to error aayega aur save nahi hoga
    await send_greeting(client, m, m.from_user or client.me, kind, cfg=new)
    for key, value in new.items():
        save(m.chat.id, key, value)
    save(m.chat.id, f"{kind}_on", True)
    await m.reply_text(f"✅ {kind} set ho gaya, preview bhej diya.")


@admin_cmd(["delwelcome", "delgoodbye", "resetwelcome", "resetgoodbye"], "can_change_info")
async def reset_text(client, m):
    kind = re.sub(r"^(del|reset)", "", m.command[0].lower())
    save(m.chat.id, kind, "")
    save(m.chat.id, f"{kind}_media", None)
    await m.reply_text(f"✅ {kind} message default pe aa gaya.")


@admin_cmd(["welcome", "goodbye", "antiabuse"], "can_change_info")
async def toggle(client, m):
    kind = m.command[0].lower()
    value = arg(m).lower()
    if not value and kind != "antiabuse":
        state = "on" if get_settings(m.chat.id).get(f"{kind}_on", True) else "off"
        await m.reply_text(f"{kind} abhi {state} hai. Preview:")
        return await send_greeting(client, m, m.from_user or client.me, kind)
    if value not in ("on", "off"):
        return await m.reply_text(f"Aise likho: /{kind} on  ya  /{kind} off")
    save(m.chat.id, f"{kind}_on", value == "on")
    await m.reply_text(f"✅ {kind} {value}.")


@NoxxBot.on_message(filters.command("adminhelp", PREFIX))
async def admin_help(client, m: Message):
    await m.reply_text(
        "🛡 **Admin commands**\n\n"
        "/ban /unban /kick\n/mute /tmute 10m /unmute\n/warn /warns /resetwarns\n"
        "/pin /unpin /del /purge\n/lock /unlock /locks (link, forward, sticker, media)\n"
        "/antiflood 5 | off\n/addbl /rmbl /blacklist\n/antiabuse on | off\n"
        "/welcome on | off  /setwelcome /resetwelcome\n/goodbye on | off  /setgoodbye /resetgoodbye"
    )


# ---------- Auto protection ----------
async def admin_ids(client, chat_id):
    cached = _admins.get(chat_id)
    if cached and time.time() - cached[0] < 60:
        return cached[1]
    ids = set()
    async for member in client.get_chat_members(chat_id, filter=ChatMembersFilter.ADMINISTRATORS):
        ids.add(member.user.id)
    _admins[chat_id] = (time.time(), ids)
    return ids


def has_link(m):
    entities = m.entities or m.caption_entities or []
    if any(e.type in (MessageEntityType.URL, MessageEntityType.TEXT_LINK) for e in entities):
        return True
    return bool(re.search(r"(t\.me/|https?://|www\.)", m.text or m.caption or "", re.I))


def broken_rule(m, cfg):
    locked = cfg.get("locks", [])
    if "link" in locked and has_link(m):
        return True
    if "forward" in locked and (getattr(m, "forward_origin", None) or getattr(m, "forward_date", None)):
        return True
    if "sticker" in locked and (m.sticker or m.animation):
        return True
    if "media" in locked and (m.photo or m.video or m.document or m.audio or m.voice or m.video_note):
        return True
    text = (m.text or m.caption or "").lower()
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in cfg.get("blacklist", []))


async def protect(client, m: Message, new_message=True):
    anon = is_anon_admin(m)  # anonymous admin ka sender_chat group hi hota hai
    if not anon and (not m.from_user or m.sender_chat):
        return
    cfg = get_settings(m.chat.id)
    limit = cfg.get("flood", 0) if new_message and not anon else 0
    abusive = cfg.get("antiabuse_on", True) and bool(ABUSE.search(m.text or m.caption or ""))
    broken = broken_rule(m, cfg)
    if not (limit or abusive or broken):
        return
    flooding = False
    try:
        is_admin = anon or m.from_user.id in await admin_ids(client, m.chat.id)
        if is_admin:
            # admin ko sirf gali pe roko
            if not abusive or (m.text or "").startswith(("/addbl", "/rmbl", "!addbl", "!rmbl")):
                return
        elif limit:
            times = _flood[(m.chat.id, m.from_user.id)]
            now = time.time()
            times.append(now)
            while times and now - times[0] > 10:
                times.popleft()
            flooding = len(times) >= limit
        if not (flooding or abusive or broken):
            return
        await m.delete()
    except Exception as e:
        print(f"Protect error: {e}")
        return
    if flooding:
        times.clear()
    try:
        if is_admin:
            who = "ek anonymous admin" if anon else f"admin {m.from_user.mention}"
            await client.send_message(m.chat.id, f"🚨 Dhyan do: {who} gali de raha hai. Message delete kar diya.")
        elif abusive or flooding:
            minutes = ABUSE_MUTE_MIN if abusive else 5
            why = "gali dene" if abusive else "flood"
            until = datetime.now() + timedelta(minutes=minutes)
            await client.restrict_chat_member(m.chat.id, m.from_user.id, ChatPermissions(), until_date=until)
            await client.send_message(m.chat.id, f"🔇 {m.from_user.mention} {why} ki wajah se {minutes} min mute.")
    except Exception as e:
        print(f"Mute/notify error: {e}")
    m.stop_propagation()  # delete hue message pe chatbot reply na kare


@NoxxBot.on_message(filters.group & ~filters.service, group=-1)
async def protect_new(client, m: Message):
    await protect(client, m)


@NoxxBot.on_edited_message(filters.group, group=-1)
async def protect_edited(client, m: Message):
    await protect(client, m, new_message=False)


# ---------- Join / leave ----------
async def announce(client, m, user, kind, default=None):
    if user.is_bot or not get_settings(m.chat.id).get(f"{kind}_on", True):
        return
    await send_greeting(client, m, user, kind, default)


# group=-3: start.py wali start photo naye members ko na jaye
@NoxxBot.on_message(filters.new_chat_members, group=-3)
async def welcome(client, m: Message):
    if any(u.id == client.me.id for u in m.new_chat_members):
        return  # bot khud add hua: start.py ka message chalne do
    try:
        for user in m.new_chat_members:
            await announce(client, m, user, "welcome")
    except Exception as e:
        print(f"Welcome error: {e}")
    m.stop_propagation()


@NoxxBot.on_message(filters.left_chat_member, group=8)
async def goodbye(client, m: Message):
    user = m.left_chat_member
    if user.id == client.me.id:
        return
    removed = m.from_user and m.from_user.id != user.id
    await announce(client, m, user, "goodbye", "🚫 {name} ko {chat} se hata diya gaya." if removed else None)
