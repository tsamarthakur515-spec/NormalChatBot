"""Bot ke har message ke normal emoji ko premium emoji se badalta hai"""
import random
import re

from pyrogram import raw

from NoxxNetwork import NoxxBot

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

BMP = (
    "\u231a\u231b\u23e9-\u23ec\u23f0\u23f3\u25fd\u25fe\u2614\u2615\u263a\u2648-\u2653\u267f\u2693\u26a1"
    "\u26aa\u26ab\u26bd\u26be\u26c4\u26c5\u26ce\u26d4\u26ea\u26f2\u26f3\u26f5\u26fa\u26fd\u2705\u270a\u270b"
    "\u2728\u274c\u274e\u2753-\u2755\u2757\u2764\u2795-\u2797\u27b0\u27bf\u2b1b\u2b1c\u2b50\u2b55"
)
MOD = "[\ufe0f\u20e3\U0001f3fb-\U0001f3ff\U000e0020-\U000e007f]*"
EMOJI = re.compile(
    "(?:[\U0001f1e6-\U0001f1ff]{2}|[\U0001f300-\U0001faff" + BMP + "]|[\u2194-\u2bff](?=\ufe0f))"
    + MOD + "(?:\u200d[\u2194-\u2bff\U0001f300-\U0001faff]" + MOD + ")*"
)
premium = []  # (id, asli emoji)


def u16(text):
    """Telegram offsets UTF-16 mein ginta hai"""
    return len(text.encode("utf-16-le")) // 2


async def load_emojis():
    if premium:
        return
    docs = await NoxxBot.invoke(
        raw.functions.messages.GetCustomEmojiDocuments(document_id=EMOJI_IDS)
    )
    for doc in docs:
        for attr in getattr(doc, "attributes", []):
            alt = getattr(attr, "alt", None)
            if alt:
                premium.append((doc.id, alt))
                break


def convert(message, entities):
    entities = list(entities or [])
    ready = [e for e in entities if isinstance(e, raw.types.MessageEntityCustomEmoji)]
    parts, edits, added = [], [], []
    last = old_pos = new_pos = 0
    for match in EMOJI.finditer(message):
        before = message[last:match.start()]
        parts.append(before)
        old_pos += u16(before)
        new_pos += u16(before)
        old = new = match.group()
        if not any(e.offset <= old_pos < e.offset + e.length for e in ready):
            new = ""  # premium na mile to normal emoji hata do
            if premium and len(added) + len(ready) < 100:
                doc_id, new = random.choice(premium)
                added.append(raw.types.MessageEntityCustomEmoji(
                    offset=new_pos, length=u16(new), document_id=doc_id
                ))
        parts.append(new)
        edits.append((old_pos, u16(old), u16(new)))
        old_pos += u16(old)
        new_pos += u16(new)
        last = match.end()
    parts.append(message[last:])

    def move(pos):
        shift = 0
        for start, old_len, new_len in edits:
            if pos >= start + old_len:
                shift += new_len - old_len
            elif pos > start:
                return start + shift + new_len
        return pos + shift

    for e in entities:
        start, end = move(e.offset), move(e.offset + e.length)
        e.offset, e.length = start, end - start
    result = sorted([e for e in entities if e.length > 0] + added, key=lambda e: e.offset)
    return "".join(parts), result or None


def write_quote(self, *args):
    """Library quote ka purana code bhejti hai, isliye naya (0xF1CCAAAC) bhejo"""
    return b"".join(n.to_bytes(4, "little") for n in (0xF1CCAAAC, 0, self.offset, self.length))


raw.types.MessageEntityBlockquote.write = write_quote


def add_quote(result):
    """Poore message ko quote box mein daalo (code block wale message chhod kar)"""
    message, entities = result["message"], result["entities"] or []
    skip = (raw.types.MessageEntityBlockquote, raw.types.MessageEntityPre)
    if not message.strip():
        print("DEBUG quote: skipped (empty message)")
        return result
    if any(isinstance(e, skip) for e in entities):
        print("DEBUG quote: skipped (already has blockquote/pre)")
        return result
    quote = raw.types.MessageEntityBlockquote(offset=0, length=u16(message))
    print(f"DEBUG quote: ADDED blockquote entity, offset=0 length={u16(message)}")
    return {"message": message, "entities": [quote, *entities]}


original_parse = NoxxBot.parser.parse


async def premium_parse(text, mode=None):
    result = await original_parse(text, mode)
    try:
        if EMOJI.search(result["message"]):
            try:
                await load_emojis()
            except Exception as e:
                print(f"Emoji error: {e}")
            message, entities = convert(result["message"], result["entities"])
            if message.strip():
                result = {"message": message, "entities": entities}
    except Exception as e:
        print(f"Emoji error: {e}")
    try:
        result = add_quote(result)
    except Exception as e:
        print(f"Quote error: {e}")
    return result


NoxxBot.parser.parse = premium_parse
