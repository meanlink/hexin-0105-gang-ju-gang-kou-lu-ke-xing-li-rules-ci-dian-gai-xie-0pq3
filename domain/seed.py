"""Synthetic ferry timetable, controlled wording and baggage readout walkthrough."""
import json
from pathlib import Path

from domain import advice, book, inquiry, policies, routes, wording

FIXTURES = Path(__file__).resolve().parents[1]/"fixtures"
BOUNDS = {"first_day":"2030-01-01","until_day":"2050-12-31"}
WORDS = (
    ("terminal","EAST-PIER","east pier","东码头","any"),
    ("terminal","EAST-ANNEX","pier 2","副码头","any"),
    ("terminal","NORTH-PIER","north pier","北码头","any"),
    ("terminal","ISLAND-LANDING","island landing","海岛客站","any"),
    ("item","case","carry on case","行李箱","any"),
    ("item","case","briefcase","手提箱","any"),
    ("item","case","duffel","软包","any"),
    ("item","camp-kit","duffel","软包","EAST-ANNEX"),
    ("item","bike","bicycle","自行车","any"),
    ("item","bike","folding bike","折叠自行车","any"),
    ("item","camp-kit","camp kit","露营装备","any"),
    ("item","sports-gear","sports gear","运动装备","any"),
    ("bulky","bulky","big item","大件","any"),
    ("state","folded","folded","已折叠","any"),
    ("state","open","unfolded","未折叠","any"),
)
# Previous shift at East Pier: seven wheeled suitcases, one bicycle, one tent and one racket set.
BULKY_HISTORY = (
    ("EAST-PIER","case",7),
    ("EAST-PIER","bike",1),
    ("EAST-PIER","camp-kit",1),
    ("EAST-PIER","sports-gear",1),
)
RULES = {
    "BAY-CABIN-CASE":{"item":"case","jurisdiction":"BAY-WATER","carrier":"BAY-LINK","vessel_class":"shuttle",
                     "line_scope":"BAY-SHUTTLE","outcome":"cabin","max_weight_g":8000,
                     "max_long_mm":550,"max_middle_mm":350,"max_short_mm":230,
                     "reason":"Shuttle cabin has a small under-seat bay"},
    "PORT-CASE-HOLD":{"item":"case","outcome":"hold","max_weight_g":24000,"max_long_mm":1000,
                      "max_middle_mm":700,"max_short_mm":600,"reason":"Suitcases accepted at the staffed hold counter"},
    "BAY-OPEN-VETO":{"item":"bike","carrier":"BAY-LINK","vessel_class":"shuttle","outcome":"deny",
                     "fold_condition":"open","max_weight_g":100000,"max_long_mm":20000,"max_middle_mm":20000,
                     "max_short_mm":20000,"max_pieces":12,"reason":"Open bicycle frames are excluded from the shuttle"},
    "BAY-FOLDED-HOLD":{"item":"bike","carrier":"BAY-LINK","vessel_class":"shuttle","outcome":"hold",
                       "fold_condition":"folded","max_weight_g":18000,"max_long_mm":900,"max_middle_mm":650,
                       "max_short_mm":350,"reason":"Packed folded frames fit the shuttle hold rack"},
    "PORT-BIKE-DECK":{"item":"bike","outcome":"deck","max_weight_g":30000,"max_long_mm":2000,
                      "max_middle_mm":1000,"max_short_mm":800,"reason":"Bicycle stowage requires a designated cargo deck"},
    "PORT-KIT-DECK":{"item":"camp-kit","outcome":"deck","max_weight_g":18000,"max_long_mm":950,
                     "max_middle_mm":550,"max_short_mm":460,"reason":"Camping bundles listed on the deck manifest"},
    "PORT-SPORT-HOLD":{"item":"sports-gear","outcome":"hold","max_weight_g":17000,"max_long_mm":1500,
                       "max_middle_mm":600,"max_short_mm":400,"reason":"Sports equipment secured in the checked hold"},
}


def fixture(name):
    return json.loads((FIXTURES/name).read_text(encoding="utf-8"))


def line_for(key,**overrides):
    info = next(row for row in fixture("harbour.json")["lines"] if row["line"]==key)
    return {"expected_revision":0,**BOUNDS,**info,**overrides}


def rules_for(key,**overrides):
    defaults = {"book":"BAGGAGE-ONE","expected_edit":0,"jurisdiction":"any","carrier":"any","vessel_class":"any",
                "line_scope":"any","fold_condition":"any","max_pieces":1,**BOUNDS}
    return {**defaults,"rule":key,**RULES[key],**overrides}


def term_for(phrase,**overrides):
    return {"book":"BAGGAGE-ONE","expected_edit":0,"term":phrase,"slot":"item","locale":"en",
            "terminal_scope":"any","target":"case","source_ref":"DESK-READOUT-06",**overrides}


def passenger(case="case",**overrides):
    return {"locale":"zh" if case=="catty" else "en","counter":"EAST-PIER","sailing":"BOAT-SHUTTLE",
            "query":fixture("counter-phrases.json")[case],**overrides}


def sign(conn,key,base,effective):
    review = book.review(conn,{"book":key})
    return book.publish(conn,{"book":key,"base":base,"effective_at":effective,"expected_digest":review["digest"],
                              "expected_edit":review["book"]["edit_sequence"],"release_ref":"HARBOUR-SIGNATURE"})


def seed(conn):
    map_data = fixture("harbour.json")
    if book.newest(conn) is None:
        for terminal in map_data["terminals"]:
            routes.register_terminal(conn,terminal)
        for line in map_data["lines"]:
            routes.revise_line(conn,line_for(line["line"]))
        for vessel in map_data["sailings"]:
            departure = f"{map_data['day']}T{vessel['departure']}Z"
            routes.add_sailing(conn,{**vessel,"departure_at":departure,"line_revision":1})
        book.open_book(conn,{"book":"BAGGAGE-ONE"})
        revision = 0
        for i,(slot,target,en,zh,scope) in enumerate(WORDS,1):
            term_target = target if slot!="bulky" else "bulky"
            for locale,token in (("en",en),("zh",zh)):
                response = wording.put_term(conn,term_for(token,expected_edit=revision,locale=locale,slot=slot,
                    target=term_target,terminal_scope=scope,source_ref=f"COUNTER-SHEET-{i:02}"))
                revision = response["edit_sequence"]
        for counter,item,observed in BULKY_HISTORY:
            inquiry.record_observation(conn,{"counter":counter,"item":item,"observed":observed})
        for rule in RULES:
            response = policies.put_rule(conn,rules_for(rule,expected_edit=revision))
            revision = response["edit_sequence"]
        sign(conn,"BAGGAGE-ONE",None,"2023-04-01T00:00:00Z")
    return {"operator_group":map_data["name"],"fixture_sailing_day":map_data["day"]}


def demo(conn):
    cabin = advice.issue(conn,passenger())
    binding = advice.attach(conn,{"advice":cabin["advice"],"counter":"EAST-PIER","booking":"BOOK-TRAIN-18",
                                  "operator_note":"Cabin allowance confirmed at East desk"})
    catty = advice.inspect(conn,passenger("catty"))
    precise = advice.inspect(conn,passenger("catty",measure_profile="regional-catty"))
    unfolded = advice.inspect(conn,passenger("bike_open"))
    routes.suspend(conn,{"line":"BAY-SHUTTLE","expected_revision":1,"reason":"Sailing operator stopped the route"})
    stopped = advice.inspect(conn,passenger())
    return {"cabin_ruling":cabin,"attached":binding,"ambiguous_catty":catty,"explicit_catty_profile":precise,
            "operator_veto":unfolded,"suspended_line":stopped}
