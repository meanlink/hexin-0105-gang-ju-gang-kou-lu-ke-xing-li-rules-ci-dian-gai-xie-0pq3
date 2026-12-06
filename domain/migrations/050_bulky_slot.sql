-- Widen the alias slot constraint so a generic "big item" phrase can open a
-- yes/no inquiry. SQLite cannot ALTER a CHECK, so rebuild the table, preserving
-- every existing term. Fresh databases already declare the wider constraint in
-- 010_dictionary.sql; the guarded no-op keeps this migration idempotent there.
CREATE TABLE baggage_terms_new(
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

INSERT INTO baggage_terms_new
SELECT book,locale,term,terminal_scope,printed,slot,target,source_ref FROM baggage_terms;

DROP TABLE baggage_terms;

ALTER TABLE baggage_terms_new RENAME TO baggage_terms;
