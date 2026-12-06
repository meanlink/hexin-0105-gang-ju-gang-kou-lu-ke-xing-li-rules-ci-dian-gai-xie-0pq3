"""Sign policy books for a separate effective clock from passenger travel dates."""
from hashlib import sha256
import json
import time

from domain.fields import LOCALES,clock,code,fail,number,stamp,text


def record(conn,key):
    row = conn.execute("SELECT * FROM policy_books WHERE book=?",(key,)).fetchone()
    if not row:
        fail("Unknown baggage rulebook","book_missing",404)
    return dict(row)


def newest(conn):
    row = conn.execute("SELECT * FROM policy_books WHERE state='signed' ORDER BY effective_at DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def active(conn,known_at=None):
    check_at = int(time.time()) if known_at is None else known_at
    row = conn.execute(
        "SELECT * FROM policy_books WHERE state='signed' AND effective_at<=? ORDER BY effective_at DESC LIMIT 1",
        (check_at,),
    ).fetchone()
    if not row:
        fail("No passenger book is currently effective","book_pending",503)
    return dict(row)


def expected_base(body):
    return code(body,"base") if body.get("base") is not None else None


def require_base(conn,expected):
    head = newest(conn)
    if (head["book"] if head else None)!=expected:
        fail("The signed rulebook chain advanced before publication","book_changed",409)
    return head


def open_book(conn,body,role=None):
    key = code(body,"book")
    base = expected_base(body)
    require_base(conn,base)
    conn.execute("INSERT INTO policy_books(book,base,state) VALUES(?,?,'draft')",(key,base))
    if base:
        conn.execute(
            "INSERT INTO baggage_terms SELECT ?,locale,term,terminal_scope,printed,slot,target,source_ref "
            "FROM baggage_terms WHERE book=?",(key,base),
        )
        conn.execute(
            "INSERT INTO carriage_rules SELECT ?,rule,item,jurisdiction,carrier,vessel_class,line_scope,first_day,"
            "until_day,outcome,fold_condition,max_weight_g,max_long_mm,max_middle_mm,max_short_mm,max_pieces,reason "
            "FROM carriage_rules WHERE book=?",(key,base),
        )
    return record(conn,key)


def editable(conn,body):
    key = code(body,"book")
    expected = number(body,"expected_edit",0,1000000)
    row = record(conn,key)
    if row["state"]!="draft" or row["edit_sequence"]!=expected:
        fail("Book was signed or changed after the editor opened it","draft_moved",409)
    return key


def advance(conn,key):
    conn.execute("UPDATE policy_books SET edit_sequence=edit_sequence+1 WHERE book=?",(key,))
    return record(conn,key)["edit_sequence"]


def review(conn,body,role=None):
    key = code(body,"book")
    basis = record(conn,key)
    terms = [dict(row) for row in conn.execute(
        "SELECT * FROM baggage_terms WHERE book=? ORDER BY locale,term,terminal_scope",(key,),
    )]
    rules = [dict(row) for row in conn.execute(
        "SELECT * FROM carriage_rules WHERE book=? ORDER BY rule",(key,),
    )]
    errors = []
    if not terms:
        errors.append("empty_vocabulary")
    if not any(rule["outcome"]!="deny" for rule in rules):
        errors.append("no_carriage_rule")
    restricted_items = {rule["item"] for rule in rules}
    for locale in LOCALES:
        slotted = {term["target"] for term in terms if term["slot"]=="item" and term["locale"]==locale}
        missing = sorted(restricted_items-slotted)
        if missing:
            errors.append(f"terms_missing:{locale}:" + ",".join(missing))
    proof = {"book":key,"base":basis["base"],"edit_sequence":basis["edit_sequence"],"terms":terms,"rules":rules}
    digest = sha256(json.dumps(proof,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"book":basis,"digest":digest,"term_count":len(terms),"rule_count":len(rules),"issues":errors}


def publish(conn,body,role=None):
    key = editable(conn,body)
    source = expected_base(body)
    head = require_base(conn,source)
    proof = review(conn,{"book":key})
    expected = text(body,"expected_digest",low=64,high=64)
    effective = clock(body,"effective_at")
    reference = text(body,"release_ref",low=8)
    if proof["book"]["base"]!=source or proof["digest"]!=expected:
        fail("Book rules or vocabulary no longer match the reviewed draft","book_proof_changed",409)
    if head and effective<=head["effective_at"]:
        fail("Book activation must advance from its signed predecessor","book_time_order",409)
    if head and effective<int(time.time()):
        fail("A successor rulebook cannot be backdated","book_backdate",409)
    if proof["issues"]:
        fail("Book review incomplete: "+", ".join(proof["issues"]),"book_review_issues",409)
    conn.execute(
        "UPDATE policy_books SET state='signed',effective_at=?,decision_digest=?,release_ref=? WHERE book=?",
        (effective,expected,reference,key),
    )
    return record(conn,key)


def book_timeline(conn,body,role=None):
    current = active(conn)
    history = [dict(row) for row in conn.execute(
        "SELECT * FROM policy_books WHERE state='signed' ORDER BY effective_at DESC LIMIT 20",
    )]
    return {"active_book":current["book"],"timeline":[
        {**item,"effective_at":stamp(item["effective_at"])} for item in history
    ]}
