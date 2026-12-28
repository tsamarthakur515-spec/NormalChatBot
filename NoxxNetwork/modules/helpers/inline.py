from pyrogram.types import InlineKeyboardButton

from config import SUPPORT_GRP, UPDATE_CHNL
from NoxxNetwork import OWNER
from NoxxNetwork import NoxxBot

# kurigram (requirements.txt) supports real colored inline buttons via
# ButtonStyle (PRIMARY/SUCCESS/DANGER). Fallback to a plain button if the
# installed library build doesn't support it, so the bot never crashes.
try:
    from pyrogram.enums import ButtonStyle

    _PRIMARY = ButtonStyle.PRIMARY
    _SUCCESS = ButtonStyle.SUCCESS
    _DANGER = ButtonStyle.DANGER
except Exception:
    _PRIMARY = _SUCCESS = _DANGER = None


def _btn(text: str, style=None, **kwargs) -> InlineKeyboardButton:
    if style is not None:
        try:
            return InlineKeyboardButton(text, style=style, **kwargs)
        except TypeError:
            pass
    return InlineKeyboardButton(text, **kwargs)


DEV_OP = [
    [
        _btn("👑 ᴏᴡɴᴇʀ", _PRIMARY, user_id=OWNER),
        _btn("💬 sᴜᴘᴘᴏʀᴛ", _SUCCESS, url=f"https://t.me/{SUPPORT_GRP}"),
    ],
    [
        _btn(
            "➕ ᴀᴅᴅ ᴍᴇ ʙᴀʙʏ",
            _PRIMARY,
            url=f"https://t.me/{NoxxBot.username}?startgroup=true",
        ),
    ],
    [
        _btn("📜 ʜᴇʟᴘ & ᴄᴍᴅs", _SUCCESS, callback_data="HELP"),
    ],
    [
        _btn("🔗 sᴏᴜʀᴄᴇ", _PRIMARY, callback_data="SOURCE"),
        _btn("ℹ️ ᴀʙᴏᴜᴛ", _PRIMARY, callback_data="ABOUT"),
    ],
]

PNG_BTN = [
    [
        _btn(
            "➕ ᴀᴅᴅ ᴍᴇ ʙᴀʙʏ",
            _PRIMARY,
            url=f"https://t.me/{NoxxBot.username}?startgroup=true",
        ),
    ],
    [
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


BACK = [
    [
        _btn("🔙 ʙᴀᴄᴋ", _PRIMARY, callback_data="BACK"),
    ],
]


HELP_BTN = [
    [
        _btn("🤖 ᴄʜᴀᴛʙᴏᴛ", _SUCCESS, callback_data="CHATBOT_CMD"),
        _btn("🛠️ ᴛᴏᴏʟs", _SUCCESS, callback_data="TOOLS_DATA"),
    ],
    [
        _btn("🔙 ʙᴀᴄᴋ", _PRIMARY, callback_data="BACK"),
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


CLOSE_BTN = [
    [
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


CHATBOT_ON = [
    [
        _btn("✅ ᴇɴᴀʙʟᴇ", _SUCCESS, callback_data="addchat"),
        _btn("🚫 ᴅɪsᴀʙʟᴇ", _DANGER, callback_data="rmchat"),
    ],
]


MUSIC_BACK_BTN = [
    [
        _btn("🔜 sᴏᴏɴ", _PRIMARY, callback_data="soom"),
    ],
]

S_BACK = [
    [
        _btn("🔙 ʙᴀᴄᴋ", _PRIMARY, callback_data="SBACK"),
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


CHATBOT_BACK = [
    [
        _btn("🔙 ʙᴀᴄᴋ", _PRIMARY, callback_data="CHATBOT_BACK"),
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


HELP_START = [
    [
        _btn("📖 ʜᴇʟᴘ", _SUCCESS, callback_data="HELP"),
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


HELP_BUTN = [
    [
        _btn(
            "📖 ʜᴇʟᴘ", _SUCCESS, url=f"https://t.me/{NoxxBot.username}?start=help"
        ),
        _btn("❌ ᴄʟᴏsᴇ", _DANGER, callback_data="CLOSE"),
    ],
]


ABOUT_BTN = [
    [
        _btn("💬 sᴜᴘᴘᴏʀᴛ", _SUCCESS, url=f"https://t.me/{SUPPORT_GRP}"),
        _btn("📖 ʜᴇʟᴘ", _SUCCESS, callback_data="HELP"),
    ],
    [
        _btn("👑 ᴏᴡɴᴇʀ", _PRIMARY, user_id=OWNER),
        _btn("🔗 sᴏᴜʀᴄᴇ", _PRIMARY, callback_data="SOURCE"),
    ],
    [
        _btn("📢 ᴜᴘᴅᴀᴛᴇs", _PRIMARY, url=f"https://t.me/{UPDATE_CHNL}"),
        _btn("🔙 ʙᴀᴄᴋ", _PRIMARY, callback_data="BACK"),
    ],
]
