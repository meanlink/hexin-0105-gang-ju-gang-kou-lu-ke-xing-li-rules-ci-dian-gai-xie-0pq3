"""Apply desk-scoped alias entries while preserving references and measured spans."""
from domain import book, routes
from domain.fields import BULKY_SLOT, ITEMS, LOCALES, WORD_SLOTS, choice, code, fail, text, words

DIRECTIONS = {"from":"origin","to":"destination","从":"origin","到":"destination","往":"destination"}
UNITS = {"kg","g","lb","lbs","cm","mm","m","ft","inch","in","inches","斤","千","克","磅","公","厘","毫","米","英"}
STATE = ("folded","open")


def alias_tokens(value):
    return tuple(word for word in words(value) if word!="-")


def scope_value(body):
    return "any" if body.get("terminal_scope")=="any" else code(body,"terminal_scope")


def put_term(conn,body,role=None):
    key = book.editable(conn,body)
    locale = choice(body,"locale",LOCALES)
    scope = scope_value(body)
    written = text(body,"term",high=60)
    tokens = alias_tokens(written)
    slot = choice(body,"slot",WORD_SLOTS)
    if not tokens or len(tokens)>12 or any(word in ",+×/" for word in tokens):
        fail("Vocabulary must contain one to twelve content tokens")
    if tokens[0] in DIRECTIONS or (tokens[0] in UNITS and slot!="terminal") or tokens[0][0].isdigit():
        fail("Direction and unit grammar are reserved","reserved_slot",409)
    if scope!="any":
        routes.terminal(conn,scope)
    if slot=="terminal":
        target = code(body,"target")
        routes.terminal(conn,target)
    elif slot==BULKY_SLOT:
        # A generic "big item" phrase names no concrete category yet; it only opens a Q&A.
        target = BULKY_SLOT
    else:
        target = choice(body,"target",ITEMS if slot=="item" else STATE)
    normalized = " ".join(tokens)
    competing = conn.execute(
        "SELECT DISTINCT slot FROM baggage_terms WHERE book=? AND locale=? AND term=?",
        (key,locale,normalized),
    )
    if any(row["slot"]!=slot for row in competing):
        fail("Term cannot name different grammatical slots at different desks","term_slot_conflict",409)
    ref = text(body,"source_ref",low=6)
    conn.execute(
        "INSERT INTO baggage_terms VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(book,locale,term,terminal_scope) "
        "DO UPDATE SET printed=excluded.printed,target=excluded.target,source_ref=excluded.source_ref",
        (key,locale,normalized,scope,written,slot,target,ref),
    )
    return {"term":normalized,"target":target,"slot":slot,"edit_sequence":book.advance(conn,key)}


def terms(conn,key,locale,counter):
    entries = {}
    for row in conn.execute(
        "SELECT * FROM baggage_terms WHERE book=? AND locale=? AND terminal_scope IN ('any',?) "
        "ORDER BY terminal_scope='any' DESC,term",(key,locale,counter),
    ):
        token = tuple(row["term"].split())
        entries[token] = dict(row)
    return entries


def scans(raw_tokens,entries):
    file = [(position,token) for position,token in enumerate(raw_tokens) if token!="-"]
    compact = tuple(token for _,token in file)
    max_len = max(map(len,entries),default=0)
    start = 0
    while start<len(compact):
        token = compact[start]
        for size in range(min(max_len,len(compact)-start),0,-1):
            entry = entries.get(compact[start:start+size])
            if entry:
                finish = start+size
                yield file[start][0],file[finish-1][0]+1,entry["slot"],entry["target"]
                start = finish
                break
        else:
            if token in DIRECTIONS:
                yield file[start][0],file[start][0]+1,"direction",DIRECTIONS[token]
            start += 1


def slots(raw,entries):
    picked = {"item":set(),BULKY_SLOT:set(),"state":set(),"origin":set(),"destination":set()}
    issues,recognized,consumed = [],[],set()
    direction = None
    stop = -1
    for start,end,kind,target in scans(raw,entries):
        if kind=="direction":
            if direction:
                issues.append("terminal_direction_unresolved")
            direction = target
            stop = end
        elif kind=="terminal":
            if direction and all(value in ("the",) for value in raw[stop:start]):
                picked[direction].add(target)
            else:
                issues.append("terminal_direction_required")
            direction = None
        else:
            picked[kind].add(target)
        recognized.append({"slot":kind,"target":target,"from_token":start,"until_token":end})
        consumed.update(range(start,end))
    if direction:
        issues.append("terminal_direction_unresolved")
    for key,values in picked.items():
        if len(values)>1:
            issues.append(f"{key}_conflict")
    return {
        "picked":{key:next(iter(values)) if len(values)==1 else None for key,values in picked.items()},
        "issues":sorted(set(issues)),"recognized":recognized,
    },consumed


def remove_term(conn,body,role=None):
    key = book.editable(conn,body)
    locale = choice(body,'locale',LOCALES)
    scope = scope_value(body)
    term = ' '.join(alias_tokens(text(body,'term',high=60)))
    deleted = conn.execute(
        'DELETE FROM baggage_terms WHERE book=? AND locale=? AND term=? AND terminal_scope=?',
        (key,locale,term,scope),
    )
    if not deleted.rowcount:
        fail('No term in that draft scope','term_missing',404)
    return {'term':term,'edit_sequence':book.advance(conn,key),'state':'removed'}
