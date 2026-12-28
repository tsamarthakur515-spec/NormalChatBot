import importlib.util
import logging
import sys
import time
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient as MongoCli
from pyrogram import Client
from pyrogram.enums import ParseMode

import config


def _load_pyrogram_emoji_shim():
    """kurigram (requirements.txt) doesn't ship pyrogram.emoji like the old
    'pyrogram' package did. Abg needs it (`from pyrogram.emoji import *`),
    so load the vendored copy (NoxxNetwork/vendor/pyrogram_emoji.py) and
    register it as pyrogram.emoji before Abg gets imported."""
    if "pyrogram.emoji" in sys.modules:
        return
    shim_path = Path(__file__).resolve().parent / "vendor" / "pyrogram_emoji.py"
    if not shim_path.exists():
        return
    import pyrogram  # ensure the parent package is loaded first

    spec = importlib.util.spec_from_file_location("pyrogram.emoji", shim_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules["pyrogram.emoji"] = module
    setattr(pyrogram, "emoji", module)


_load_pyrogram_emoji_shim()

from Abg import patch

logging.basicConfig(
    format="[%(asctime)s - %(levelname)s] - %(name)s - %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[logging.FileHandler("log.txt"), logging.StreamHandler()],
    level=logging.INFO,
)

logging.getLogger("pyrogram").setLevel(logging.ERROR)
LOGGER = logging.getLogger(__name__)
boot = time.time()
mongo = MongoCli(config.MONGO_URL)
db = mongo.Anonymous
OWNER = config.OWNER_ID

class NoxxBot(Client):
    def __init__(self):
        super().__init__(
            name="NoxxBot",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            lang_code="en",
            bot_token=config.BOT_TOKEN,
            in_memory=True,
            parse_mode=ParseMode.DEFAULT,
        )

    async def start(self):
        await super().start()
        self.id = self.me.id
        self.name = self.me.first_name + " " + (self.me.last_name or "")
        self.username = self.me.username
        self.mention = self.me.mention

    async def stop(self):
        await super().stop()


NoxxBot = NoxxBot()
