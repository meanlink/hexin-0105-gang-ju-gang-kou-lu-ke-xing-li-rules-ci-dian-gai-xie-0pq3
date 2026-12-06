"""Rank matched carriage entitlements after applying vessel and operator gates."""
from domain import book, routes
from domain.fields import CLASSES, ITEMS, choice, code, day, fail, number, text

CHANNELS = ("cabin","hold","deck")
CHANNEL_ORDER = {"cabin":0,"hold":1,"deck":2,"deny":3}
AXES = ("max_long_mm","max_middle_mm","max_short_mm")


def optional_code(body,key):
    return "any" if body.get(key)=="any" else code(body,key)


def validate_scope(conn,jurisdiction,carrier,vessel,line_scope):
    if jurisdiction!="any" and not conn.execute(
        "SELECT 1 FROM terminals WHERE jurisdiction=?",(jurisdiction,),
    ).fetchone():
        fail("Unknown boarding jurisdiction","jurisdiction_missing",404)
    if carrier!="any" and not conn.execute("SELECT 1 FROM vessel_lines WHERE operator=?",(carrier,)).fetchone():
        fail("Unknown carrier","carrier_missing",404)
    if line_scope!="any":
        service = routes.line(conn,line_scope)
        if carrier not in ("any",service["operator"]):
            fail("Rule carrier does not operate the bound line","rule_line_carrier",409)
        if jurisdiction not in ("any",routes.terminal(conn,service["origin"])["jurisdiction"]):
            fail("Line does not belong to the selected boarding jurisdiction","rule_line_jurisdiction",409)
        if vessel not in ("any",service["vessel_class"]):
            fail("Rule vessel differs from the manifest class","rule_line_vessel",409)


def put_rule(conn,body,role=None):
    key = book.editable(conn,body)
    item = choice(body,"item",ITEMS)
    rule = code(body,"rule")
    jurisdiction,carrier,line_scope = (optional_code(body,field) for field in ("jurisdiction","carrier","line_scope"))
    vessel = choice(body,"vessel_class",("any",*CLASSES))
    validate_scope(conn,jurisdiction,carrier,vessel,line_scope)
    start,end = (day(body,field) for field in ("first_day","until_day"))
    if not start<end:
        fail("Rule dates must contain at least one sailing day","rule_window",409)
    outcome = choice(body,"outcome",("deny",*CHANNELS))
    state = choice(body,"fold_condition",("any","folded","open"))
    if item!="bike" and state!="any":
        fail("Only a bicycle can use a frame fold condition","fold_condition_invalid",409)
    size = tuple(number(body,key,1,20000) for key in AXES)
    if size != tuple(sorted(size,reverse=True)):
        fail("Rule sides must be entered longest first","rule_axes_order",409)
    weight = number(body,"max_weight_g",1,100000)
    pieces = number(body,"max_pieces",1,12)
    reason = text(body,"reason",low=10)
    conn.execute(
        "INSERT INTO carriage_rules VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(book,rule) DO UPDATE "
        "SET item=excluded.item,jurisdiction=excluded.jurisdiction,carrier=excluded.carrier,"
        "vessel_class=excluded.vessel_class,line_scope=excluded.line_scope,first_day=excluded.first_day,"
        "until_day=excluded.until_day,outcome=excluded.outcome,fold_condition=excluded.fold_condition,"
        "max_weight_g=excluded.max_weight_g,max_long_mm=excluded.max_long_mm,max_middle_mm=excluded.max_middle_mm,"
        "max_short_mm=excluded.max_short_mm,max_pieces=excluded.max_pieces,reason=excluded.reason",
        (key,rule,item,jurisdiction,carrier,vessel,line_scope,start,end,outcome,state,weight,*size,pieces,reason),
    )
    return {"rule":rule,"book":key,"edit_sequence":book.advance(conn,key)}


def local_rules(conn,key,item,sailing):
    return [dict(row) for row in conn.execute(
        "SELECT * FROM carriage_rules WHERE book=? AND item=? AND jurisdiction IN ('any',?) "
        "AND carrier IN ('any',?) AND vessel_class IN ('any',?) AND line_scope IN ('any',?) "
        "AND first_day<=? AND until_day>?",
        (key,item,sailing["jurisdiction"],sailing["operator"],sailing["vessel_class"],sailing["line"],
         sailing["service_day"],sailing["service_day"]),
    )]


def priority(rule):
    fields = ("line_scope","vessel_class","carrier","jurisdiction")
    specificity = tuple(rule[field]=="any" for field in fields)
    return (*specificity,CHANNEL_ORDER[rule["outcome"]],rule["rule"])


def match_limits(rule,intent,sailing):
    blocks = []
    if rule["fold_condition"] not in ("any",intent["fold_state"]):
        blocks.append("fold_state")
    if intent["weight_g"]>rule["max_weight_g"]:
        blocks.append("weight")
    for present,axis in zip(intent["dimension_mm"],AXES):
        if present>rule[axis]:
            blocks.append(axis.removeprefix("max_"))
    if intent["pieces"]>rule["max_pieces"]:
        blocks.append("piece_limit")
    if rule["outcome"]=="deck" and not sailing["cargo_deck"]:
        blocks.append("no_cargo_deck")
    return blocks


def view(rule):
    return {"rule":rule["rule"],"outcome":rule["outcome"],"reason":rule["reason"],
            "scope":{"jurisdiction":rule["jurisdiction"],"operator":rule["carrier"],
                     "vessel_class":rule["vessel_class"],"line":rule["line_scope"]}}


def decide(conn,key,intent,sailing):
    options = local_rules(conn,key,intent["item"],sailing)
    if not options:
        return {"state":"not_admissible","reason":"no_local_baggage_rule"}
    if not intent["fold_state"] and any(rule["fold_condition"]!="any" for rule in options):
        return {"state":"clarification","issues":["fold_state_required"]}
    matched,excluded = [],[]
    for rule in sorted(options,key=priority):
        reasons = match_limits(rule,intent,sailing)
        if reasons:
            excluded.append({"rule":rule["rule"],"violations":reasons})
        else:
            matched.append(rule)
    veto = next((rule for rule in matched if rule["outcome"]=="deny"),None)
    if veto:
        return {"state":"not_admissible","reason":"operator_restriction","selected":view(veto)}
    if matched:
        return {"state":"permitted","selected":view(matched[0]),"alternatives":[view(rule) for rule in matched[1:]]}
    return {"state":"not_admissible","reason":"limits_exceeded","excluded_rules":excluded}


def remove_rule(conn,body,role=None):
    key = book.editable(conn,body)
    rule = code(body,'rule')
    deleted = conn.execute('DELETE FROM carriage_rules WHERE book=? AND rule=?',(key,rule))
    if not deleted.rowcount:
        fail('No carriage rule in that draft','rule_missing',404)
    return {'rule':rule,'edit_sequence':book.advance(conn,key),'state':'removed'}
