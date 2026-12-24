"""What an email says first, for a line in a list (24 Dec 2026: half the previews opened on "You don't often get email from…",
an address in <mailto:…> or a line of underscores, so a row said nothing about its email).

snippet() takes the start of the stored text and leaves out what the mail system added: the notes on unusual senders, link
targets in <…>, picture placeholders, ruled lines, a partner's "External" tag, and the quoted email under the sender's own words.
"""
import functools
import re

LINK = re.compile(r"<\s*(?:mailto:|https?://|tel:)[^>\s]*\s*>?", re.I)
# Outlook's note on a sender who rarely writes, in the languages it comes in, up to its "why this is important" link
RARE = re.compile(r"\[?\s*(?:You don['’]t often get (?:an )?email from|Some people who received this message don['’]t often get email from|"
                  r"Einige Personen, die diese Nachricht erhalten haben, erhalten nicht oft eine E-Mail von|Sie erhalten nicht (?:oft|häufig) eine? E-?Mails? von|"
                  r"Vous ne recevez pas souvent de (?:courriers?|messages?|e-?mails?) de|Certaines personnes qui ont reçu ce message ne reçoivent pas souvent de (?:courriers?|messages?) de|"
                  r"No suele recibir correos? electrónicos? de)"
                  r".{0,160}?(?:important|wichtig ist|importante)(?:\s*(?:at|:|unter|à|en)?\s*https?://\S+)?\s*\]?", re.I | re.S)
CAUTION = re.compile(r"^\W*(?:CAUTION|WARNING|EXTERNAL(?: E?MAIL| SENDER)?|ACHTUNG|ATTENTION)\b\s*[:!\]].{0,300}?(?:content is safe|know the sender|recognize the sender|recognise the sender|sicher ist)\.?\W*", re.I | re.S)
TAG = re.compile(r"^\s*(?:[\w&.'’-]+ ){0,3}External\s+(?=(?:Hi|Hello|Hey|Dear|Hallo|Bonjour|Good)\b)")
PICTURE = re.compile(r"\[(?:cid:[^\]]*|image[^\]]*|__\w{2,20}__|signature_?\d+|(?:[\w&.'’-]+ ){0,3}(?:icon|logo|photo|bild|banner|image|button app)|"
                     r"logo(?: [\w&.'’-]+){1,3}|linked ?in|instagram|facebook|twitter|youtube)\]", re.I)   # what a signature's pictures leave behind
NOTICE = re.compile(r"^[ \t>]*(?:This (?:e-?mail|message) and any (?:files|attachments) transmitted|(?:CONFIDENTIALITY|LEGAL) NOTICE|Cet e-?mail et tous les fichiers|"
                    r"Diese E-?Mail (?:und|enthält) [^\n]{0,60}vertraulich)[^\n]*(?:\n(?![ \t>]*(?:\n|_{5,}|On |Le |[\w ]{2,12}[:：]))[^\n]+)*", re.I | re.M)
QUOTE = re.compile(r"\n\s*(?:_{10,}\s*)?(?:From|Von|De|差出人)\s*[:：]\s*\S.{0,200}?\n\s*(?:Sent|Date|Gesendet|Datum|Envoyé|送信日時)\s*[:：]|\n-{2,}\s*(?:Original Message|Ursprüngliche Nachricht|Message d'origine)", re.I | re.S)
RULE = re.compile(r"[_=*~-]{5,}")
IMAGE = re.compile(r"\[\s*https?://[^\]\s]+?(?:\.(?:png|jpe?g|gif|svg|webp|bmp)(?:[?#][^\]\s]*)?|/(?:logo|image|signature|banner)s?/[^\]\s]*)\s*\]", re.I)   # a picture left as its address
MAILTO = re.compile(r"([^\s<>]*)<\s*(?:mailto|tel):([^>\s]*)\s*>?", re.I)
READ = 1600   # how much of the text is enough: the banner, the greeting and the first lines

NOTICE_START = re.compile(r"\s(?=This (?:e-?mail|message) and any (?:files|attachments) transmitted|CONFIDENTIALITY NOTICE)", re.I)


def readable(text):
    """An email's text for whoever has to answer it (24 Dec 2026: a reply's material held 1,550 characters an email of picture
    names, signature links, link wrappers and legal notices, which pushed the older messages out). What people wrote stays, with
    the links they sent; a link a mail filter wrapped says where it really goes."""
    from .links import _unwrap

    def address(m):   # "Ada Noel<mailto:ada@x.co>" -> "Ada Noel <ada@x.co>"; an address said twice, or an empty one, once
        label, to = m.group(1), m.group(2)
        return label if not to or to.lower() in label.lower() or "@" not in to else f"{label} <{to}>".strip()

    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"https?://[^\s<>\"'\]]+", lambda m: _unwrap(m.group(0)), MAILTO.sub(address, NOTICE.sub("", RARE.sub("", t))))
    t = re.sub(rf"(?:{PICTURE.pattern}|{IMAGE.pattern})(?:\s?<\s*https?://[^>\s]*\s*>?)?", "", t, flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+(?=\n)", "", t)).strip()


@functools.lru_cache(maxsize=8192)
def snippet(text, n=255):
    """The first words of the email itself, on one line, at most n characters; the plain start when nothing else is left."""
    t = "\n" + (text or "")[:READ].replace("\r", "")
    s = CAUTION.sub(" ", RARE.sub(" ", LINK.sub("", t)))
    m = QUOTE.search(s)
    own = s[:m.start()] if m else s
    own = re.sub(r"\s+", " ", RULE.sub(" ", PICTURE.sub(" ", own))).strip()
    own = re.split(NOTICE_START, own)[0].strip() or own
    own = TAG.sub("", own) or re.sub(r"\s+", " ", RULE.sub(" ", s)).strip()   # a bare forward: what it passes on
    return own if len(own) <= n else own[:n].rsplit(" ", 1)[0] + "…"
