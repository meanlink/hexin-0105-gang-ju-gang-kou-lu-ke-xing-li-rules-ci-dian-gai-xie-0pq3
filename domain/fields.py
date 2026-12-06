"""Input types and token boundaries for port passenger requests."""
from datetime import date, datetime, timezone
import re
import unicodedata

from runtime.errors import BusinessError

CLASSES = ("shuttle","roamer","freighter")
ITEMS = ("case","bike","camp-kit","sports-gear")
LOCALES = ("en","zh")
BULKY_SLOT = "bulky"
WORD_SLOTS = ("item","terminal","state",BULKY_SLOT)
YES = ("yes","true","1","是","对")
NO = ("no","false","0","否","不是")
TOKEN = re.compile(r"[0-9]+(?:\.[0-9]+)?|[\u3400-\u9fff]|[^\W_\d\u3400-\u9fff]+|[×+/,−-]",re.UNICODE)


def fail(message,code="invalid_input",status=400):
    raise BusinessError(message,status,code=code)


def text(body,key,low=1,high=200):
    value = body.get(key)
    if not isinstance(value,str) or not low<=len(value.strip())<=high:
        fail(f"{key} must have {low} to {high} characters")
    result = unicodedata.normalize("NFKC",value.strip())
    if any(unicodedata.category(ch).startswith("C") for ch in result):
        fail(f"{key} contains control characters")
    return result


def code(body,key):
    value = text(body,key,high=35)
    if not re.fullmatch(r"[A-Z][A-Z0-9-]+",value):
        fail(f"{key} must use an uppercase port reference")
    return value


def number(body,key,minimum,maximum):
    value = body.get(key)
    if type(value) is not int or not minimum<=value<=maximum:
        fail(f"{key} must be a whole number between {minimum} and {maximum}")
    return value


def choice(body,key,allowed):
    value = text(body,key)
    if value not in allowed:
        fail(f"{key} must be one of {', '.join(allowed)}")
    return value


def day(body,key):
    value = text(body,key,low=10,high=10)
    try:
        result = date.fromisoformat(value)
    except ValueError:
        fail(f"{key} must use YYYY-MM-DD")
    if result.isoformat()!=value or not 2000<=result.year<=2099:
        fail(f"{key} must use YYYY-MM-DD between 2000 and 2099")
    return value


def clock(body,key):
    value = text(body,key,low=20,high=20)
    try:
        result = datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        fail(f"{key} must use UTC YYYY-MM-DDTHH:MM:SSZ")
    if stamp(result.timestamp())!=value or not 2000<=result.year<=2099:
        fail(f"{key} must use UTC YYYY-MM-DDTHH:MM:SSZ between 2000 and 2099")
    return int(result.timestamp())


def stamp(seconds):
    return datetime.fromtimestamp(seconds,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def words(value):
    return tuple(TOKEN.findall(unicodedata.normalize("NFKC",value).casefold()))
