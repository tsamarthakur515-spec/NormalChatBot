from typing import Callable

from pyrogram.enums import ChatMemberStatus
from pyrogram.types import Message

from NoxxNetwork import OWNER, NoxxBot


def is_admins(func: Callable) -> Callable:
    async def non_admin(c: NoxxBot, m: Message):
        if m.from_user.id == OWNER:
            return await func(c, m)

        admin = await c.get_chat_member(m.chat.id, m.from_user.id)
        if admin.status in [ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR]:
            return await func(c, m)

    return non_admin


async def no_preview(coro: Callable, *args, **kwargs):
    """Link preview disable karo, chahe installed pyrogram/kurigram build
    `disable_web_page_preview` lega ya naya `link_preview_options`.
    Purani kwarg try karo, fir nayi, fir bina kisi ke bhi call kar do
    (crash hone se behtar hai preview dikh jaye)."""
    try:
        return await coro(*args, disable_web_page_preview=True, **kwargs)
    except TypeError:
        pass
    try:
        from pyrogram.types import LinkPreviewOptions

        return await coro(
            *args, link_preview_options=LinkPreviewOptions(is_disabled=True), **kwargs
        )
    except TypeError:
        pass
    return await coro(*args, **kwargs)


from .inline import *
from .read import *
