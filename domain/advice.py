"""Translate passenger baggage intent and attach only a current ruling to a booking."""
import json
from secrets import token_hex
import time

from domain import book, dimensions, inquiry, policies, routes, wording
from domain.fields import BULKY_SLOT, LOCALES, choice, code, day, fail, stamp, text, words
from runtime.errors import BusinessError


def now():
    return int(time.time())


def optional_ref(body,key):
    return code(body,key) if body.get(key) is not None else None


def analysis(conn,body,at):
    active = book.active(conn,at)
    stamp_data = {"book":active["book"],"book_digest":active["decision_digest"]}
    expected = optional_ref(body,"expected_book")
    if expected and expected!=active["book"]:
        return {**stamp_data,"state":"refresh_book","issues":["expected_book_superseded"]}
    query = text(body,"query",high=240)
    locale = choice(body,"locale",LOCALES)
    desk = code(body,"counter")
    routes.terminal(conn,desk)
    profile = choice(body,"measure_profile",tuple(dimensions.PROFILES)) if body.get("measure_profile") is not None else None
    travel_day = day(body,"day") if body.get("day") is not None else None
    tokens = words(query)
    rewrite,used = wording.slots(tokens,wording.terms(conn,active["book"],locale,desk))
    measures = dimensions.collect(query,tokens,used,profile)
    recognized = rewrite["picked"]
    generic = recognized[BULKY_SLOT]
    # A concrete item alias and a generic "big item" phrase cannot both bind the same reading.
    generic_conflict = bool(generic and recognized["item"])
    intent = {"item":recognized["item"],"fold_state":recognized["state"],"counter":desk,
              "weight_g":measures["weight_g"],"dimension_mm":measures["dimension_mm"],"pieces":measures["pieces"]}
    missing = [name+"_required" for name in ("item","weight_g","dimension_mm") if intent[name] is None]
    issues = sorted(set(rewrite["issues"]+measures["issues"]+missing
                        +(["bulky_item_conflict"] if generic_conflict else [])))
    result = {**stamp_data,"intent":intent,"trace":rewrite["recognized"],"locale":locale}
    if generic and not generic_conflict:
        # The generic phrase names no category: ask one yes/no question at a time.
        if body.get("bulky_answer") is not None:
            answer_body = {"counter":desk,"answer":body["bulky_answer"]}
            answer_key = {"bulky_question_id":"question_id",
                          "bulky_candidates":"candidates","bulky_digest":"book_digest"}
            for key,mapped in answer_key.items():
                if key in body:
                    answer_body[mapped] = body[key]
            resolved,remaining = inquiry.apply_answer(conn,answer_body,active["decision_digest"])
            if resolved is None:
                return {**result,**inquiry.question_payload(conn,desk,active["decision_digest"],remaining)}
            intent["item"] = resolved
            # Recompute the item-required gap now that the category has been identified.
            issues = [issue for issue in issues if issue!="item_required"]
        else:
            return {**result,**inquiry.open_inquiry(conn,desk,active["decision_digest"])}
    if issues:
        return {**result,"state":"clarification","issues":issues}
    sailing_key = optional_ref(body,"sailing")
    line_key = optional_ref(body,"line")
    try:
        choices = routes.resolve(conn,desk,recognized["origin"],recognized["destination"],travel_day,sailing_key,line_key)
    except BusinessError as error:
        return {**result,"state":"route_rejected","reason":error.code,"detail":str(error)}
    if choices and not any(item["departure_at"]>at for item in choices):
        return {**result,"state":"route_unavailable","issues":["sailing_departed"]}
    choices = [item for item in choices if item["departure_at"]>at]
    if len(choices)>1:
        return {**result,"state":"select_sailing","choices":[routes.public_sailing(sailing) for sailing in choices]}
    if not choices:
        missing_route = not sailing_key and (not travel_day or not (line_key or recognized["destination"]))
        return {**result,"state":"clarification" if missing_route else "route_unavailable",
                "issues":["sailing_or_destination_date_required"] if missing_route else ["no_current_sailing"]}
    selected = choices[0]
    ruling = policies.decide(conn,active["book"],intent,selected)
    return {**result,"sailing":routes.public_sailing(selected),**ruling}


def inspect(conn,body,role=None):
    return analysis(conn,body,now())


def issue(conn,body,role=None):
    current = now()
    result = analysis(conn,body,current)
    if result["state"]!="permitted":
        return result
    advice = "BAG-"+token_hex(10).upper()
    sailing = routes.sailing(conn,result["sailing"]["sailing"])
    expiry = min(current+20*60,sailing["departure_at"])
    conn.execute(
        "INSERT INTO baggage_advices VALUES(?,?,?,?,?,?,?,?,?,?)",
        (advice,sailing["sailing"],result["book"],result["book_digest"],sailing["line_revision"],
         result["selected"]["rule"],result["selected"]["outcome"],current,expiry,
         json.dumps(result["intent"],sort_keys=True,separators=(",",":"))),
    )
    return {**result,"advice":advice,"expires_at":stamp(expiry)}


def advice_record(conn,key):
    row = conn.execute("SELECT * FROM baggage_advices WHERE advice=?",(key,)).fetchone()
    if not row:
        fail("Unknown baggage ruling","advice_missing",404)
    return dict(row)


def guard(conn,record,current):
    if record["expires_at"]<=current:
        fail("Baggage ruling expired","advice_expired",409)
    latest = book.active(conn,current)
    if (record["book"],record["book_digest"])!=(latest["book"],latest["decision_digest"]):
        fail("Baggage text or policy was superseded","advice_book_changed",409)
    selected = routes.sailing(conn,record["sailing"])
    if selected["line_revision"]!=record["line_revision"] or selected["departure_at"]<=current:
        fail("Sailing changed or departed after the baggage ruling","advice_sailing_changed",409)
    return selected


def attach(conn,body,role=None):
    key = code(body,"advice")
    booking = code(body,"booking")
    desk = code(body,"counter")
    note = text(body,"operator_note",low=8)
    current = now()
    record = advice_record(conn,key)
    selected = guard(conn,record,current)
    intent = json.loads(record["intent_body"])
    station = routes.terminal(conn,desk)
    if (desk,station["jurisdiction"])!=(intent["counter"],selected["jurisdiction"]):
        fail("Booking desk must match the ruling's authorized counter","ruling_counter_mismatch",409)
    existing = conn.execute("SELECT * FROM booking_baggage_notes WHERE booking=? OR advice=?",(booking,key)).fetchone()
    if existing:
        if (existing["booking"],existing["advice"],existing["operator_note"])!=(booking,key,note):
            fail("Booking or baggage ruling already linked differently","binding_conflict",409)
    else:
        conn.execute("INSERT INTO booking_baggage_notes VALUES(?,?,?,?)",(booking,key,current,note))
    return {"booking":booking,"advice":key,"sailing":selected["sailing"],"book":record["book"],
            "line_revision":record["line_revision"],"channel":record["outcome"],"state":"attached"}


def refresh_queue(conn):
    observed = now()
    open_notes = conn.execute(
        "SELECT a.* FROM baggage_advices a LEFT JOIN booking_baggage_notes b USING(advice) "
        "LEFT JOIN baggage_review_queue q USING(advice) WHERE b.booking IS NULL AND q.advice IS NULL"
    ).fetchall()
    for row in open_notes:
        try:
            guard(conn,dict(row),observed)
        except BusinessError as error:
            conn.execute("INSERT INTO baggage_review_queue VALUES(?,?,?)",(row["advice"],error.code,observed))


def rechecks(conn,body,role=None):
    return {"rechecks":[{**dict(row),"discovered_at":stamp(row["discovered_at"])} for row in conn.execute(
        "SELECT * FROM baggage_review_queue ORDER BY discovered_at DESC,advice LIMIT 50"
    )]}
