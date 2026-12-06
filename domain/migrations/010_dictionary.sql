CREATE TABLE policy_books(
    book TEXT PRIMARY KEY,
    base TEXT REFERENCES policy_books(book),
    edit_sequence INTEGER NOT NULL DEFAULT 0 CHECK(edit_sequence>=0),
    state TEXT NOT NULL CHECK(state IN ('draft','signed')),
    effective_at INTEGER UNIQUE,
    decision_digest TEXT,
    release_ref TEXT,
    CHECK((state='signed') = (effective_at IS NOT NULL)),
    CHECK((effective_at IS NULL) = (decision_digest IS NULL)),
    CHECK((effective_at IS NULL) = (release_ref IS NULL))
) WITHOUT ROWID;

CREATE TABLE baggage_terms(
    book TEXT NOT NULL REFERENCES policy_books(book),
    locale TEXT NOT NULL CHECK(locale IN ('en','zh')),
    term TEXT NOT NULL,
    terminal_scope TEXT NOT NULL,
    printed TEXT NOT NULL,
    slot TEXT NOT NULL CHECK(slot IN ('item','terminal','state','bulky')),
    target TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    PRIMARY KEY(book,locale,term,terminal_scope)
) WITHOUT ROWID;
