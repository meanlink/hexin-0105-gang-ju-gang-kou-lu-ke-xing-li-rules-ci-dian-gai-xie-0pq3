"""Resolve the applicable terminal jurisdiction, line revision and booked vessel."""
from domain.fields import CLASSES, choice, clock, code, day, fail, number, stamp, text


def terminal(conn,key):
    row = conn.execute("SELECT * FROM terminals WHERE terminal=?",(key,)).fetchone()
    if not row:
        fail(f"Unknown ferry terminal {key}","terminal_missing",404)
    return dict(row)


def register_terminal(conn,body,role=None):
    key = code(body,"terminal")
    name = text(body,"display_name",low=4)
    jurisdiction = code(body,"jurisdiction")
    port = code(body,"port_code")
    conn.execute("INSERT INTO terminals VALUES(?,?,?,?)",(key,name,jurisdiction,port))
    return terminal(conn,key)


def line(conn,key,revision=None):
    row = conn.execute(
        "SELECT h.*,r.revision,r.vessel_class,r.first_day,r.until_day,r.timetable_ref "
        "FROM vessel_lines h JOIN line_revisions r USING(line) "
        "WHERE h.line=? AND r.revision=COALESCE(?,h.head_revision)",(key,revision),
    ).fetchone()
    if not row:
        fail("Unknown ferry line revision","line_missing",404)
    return dict(row)


def revise_line(conn,body,role=None):
    key = code(body,"line")
    operator = code(body,"operator")
    a,b = (code(body,field) for field in ("origin","destination"))
    first,last = (day(body,key) for key in ("first_day","until_day"))
    vessel = choice(body,"vessel_class",CLASSES)
    reference = text(body,"timetable_ref",low=6)
    version = number(body,"expected_revision",0,1000000)
    if a==b or last<=first:
        fail("Ferry link needs different terminals and a nonempty sailing interval","line_geometry",409)
    terminal(conn,a)
    terminal(conn,b)
    if version:
        before = line(conn,key)
        if before["head_revision"]!=version or before["closure_note"]:
            fail("Line revision changed or service is suspended","line_moved",409)
        if (a,b,operator)!=(before["origin"],before["destination"],before["operator"]):
            fail("New operators or terminals require a different line code","line_identity",409)
        conn.execute("UPDATE vessel_lines SET head_revision=? WHERE line=?",(version+1,key))
    else:
        conn.execute("INSERT INTO vessel_lines VALUES(?,?,?,?,1,NULL)",(key,operator,a,b))
    conn.execute("INSERT INTO line_revisions VALUES(?,?,?,?,?,?)",(key,version+1,vessel,first,last,reference))
    return line(conn,key)


def suspend(conn,body,role=None):
    key = code(body,"line")
    current = line(conn,key)
    expected = number(body,"expected_revision",1,1000000)
    note = text(body,"reason",low=12)
    if current["head_revision"]!=expected or current["closure_note"]:
        fail("Line already suspended or revision does not match","line_moved",409)
    conn.execute("UPDATE vessel_lines SET closure_note=? WHERE line=?",(note,key))
    return {"line":key,"revision":expected,"state":"suspended","reason":note}


def assert_running(details,revision,day_value):
    if details["closure_note"]:
        fail("The ferry operator has suspended this line","line_suspended",409)
    if revision!=details["head_revision"]:
        fail("Sailing vessel class was superseded in the timetable","sailing_superseded",409)
    if not details["first_day"]<=day_value<details["until_day"]:
        fail("Sailing is outside its line operating period","sailing_outside_window",409)


def add_sailing(conn,body,role=None):
    key = code(body,"sailing")
    selected = code(body,"line")
    revision = number(body,"line_revision",1,1000000)
    board = clock(body,"departure_at")
    position = code(body,"boarding_code")
    deck = body.get("cargo_deck")
    if type(deck) is not bool:
        fail("Sailing needs an explicit cargo deck flag")
    assert_running(line(conn,selected),revision,stamp(board)[:10])
    conn.execute("INSERT INTO sailings VALUES(?,?,?,?,?,?)",(key,selected,revision,board,position,int(deck)))
    return sailing(conn,key)


def sailing(conn,key):
    row = conn.execute(
        "SELECT s.*,h.operator,h.origin,h.destination,t.jurisdiction "
        "FROM sailings s JOIN vessel_lines h USING(line) JOIN terminals t ON t.terminal=h.origin WHERE s.sailing=?",
        (key,),
    ).fetchone()
    if not row:
        fail("Unknown sailing","sailing_missing",404)
    result = dict(row)
    current = line(conn,result["line"])
    result["service_day"] = stamp(result["departure_at"])[:10]
    assert_running(current,result["line_revision"],result["service_day"])
    result["vessel_class"] = current["vessel_class"]
    result["cargo_deck"] = bool(result["cargo_deck"])
    return result


def public_sailing(result):
    return {**result,"departure_at":stamp(result["departure_at"])}


def resolve(conn,counter,origin,destination,day_value,sailing_key=None,line_key=None):
    this_desk = terminal(conn,counter)
    outbound = terminal(conn,origin) if origin else this_desk
    if outbound["jurisdiction"]!=this_desk["jurisdiction"]:
        fail("Desk has no jurisdiction over the requested boarding terminal","foreign_counter",409)
    if sailing_key:
        selected = sailing(conn,sailing_key)
        conflicts = ((origin and origin!=selected["origin"]) or (destination and destination!=selected["destination"])
                     or (day_value and day_value!=selected["service_day"]) or (line_key and line_key!=selected["line"]))
        if conflicts:
            fail("Requested route conflicts with the selected sailing","conflicting_sailing",409)
        if selected["jurisdiction"]!=this_desk["jurisdiction"]:
            fail("Desk has no jurisdiction over this sailing","foreign_counter",409)
        return [selected]
    if line_key and day_value:
        selected = line(conn,line_key)
        assert_running(selected,selected["revision"],day_value)
        if (origin and origin!=selected["origin"]) or (destination and destination!=selected["destination"]):
            fail("Direction slots conflict with the named line","conflicting_line",409)
        outbound = terminal(conn,selected["origin"])
        if outbound["jurisdiction"]!=this_desk["jurisdiction"]:
            fail("Desk has no jurisdiction over this line","foreign_counter",409)
        destination = selected["destination"]
    if not destination or not day_value:
        return []
    start = clock({"day":day_value+"T00:00:00Z"},"day")
    hits = conn.execute(
        "SELECT s.sailing FROM sailings s JOIN vessel_lines h USING(line) "
        "WHERE h.origin=? AND h.destination=? AND h.closure_note IS NULL AND h.head_revision=s.line_revision "
        "AND s.departure_at>=? AND s.departure_at<? AND (? IS NULL OR h.line=?) ORDER BY s.departure_at,s.sailing",
        (outbound["terminal"],destination,start,start+86400,line_key,line_key),
    )
    return [sailing(conn,row["sailing"]) for row in hits]


def list_routes(conn,body,role=None):
    origin = code(body,"origin") if body.get("origin") is not None else None
    result = resolve(conn,code(body,"counter"),origin,code(body,"destination"),day(body,"day"))
    return {"sailings":[public_sailing(selected) for selected in result]}
