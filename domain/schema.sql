CREATE TABLE terminals(
    terminal TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    port_code TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE vessel_lines(
    line TEXT PRIMARY KEY,
    operator TEXT NOT NULL,
    origin TEXT NOT NULL REFERENCES terminals(terminal),
    destination TEXT NOT NULL REFERENCES terminals(terminal),
    head_revision INTEGER NOT NULL CHECK(head_revision>0),
    closure_note TEXT,
    CHECK(origin<>destination)
) WITHOUT ROWID;

CREATE TABLE line_revisions(
    line TEXT NOT NULL REFERENCES vessel_lines(line),
    revision INTEGER NOT NULL CHECK(revision>0),
    vessel_class TEXT NOT NULL CHECK(vessel_class IN ('shuttle','roamer','freighter')),
    first_day TEXT NOT NULL,
    until_day TEXT NOT NULL,
    timetable_ref TEXT NOT NULL,
    PRIMARY KEY(line,revision),
    CHECK(first_day<until_day)
) WITHOUT ROWID;

CREATE TABLE sailings(
    sailing TEXT PRIMARY KEY,
    line TEXT NOT NULL,
    line_revision INTEGER NOT NULL,
    departure_at INTEGER NOT NULL,
    boarding_code TEXT NOT NULL,
    cargo_deck INTEGER NOT NULL CHECK(cargo_deck IN (0,1)),
    CHECK(length(boarding_code)>0),
    FOREIGN KEY(line,line_revision) REFERENCES line_revisions(line,revision),
    UNIQUE(line,departure_at)
) WITHOUT ROWID;

CREATE INDEX sailing_day_lines ON sailings(departure_at,line);
