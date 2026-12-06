CREATE TABLE baggage_advices(
    advice TEXT PRIMARY KEY,
    sailing TEXT NOT NULL REFERENCES sailings(sailing),
    book TEXT NOT NULL REFERENCES policy_books(book),
    book_digest TEXT NOT NULL,
    line_revision INTEGER NOT NULL,
    selected_rule TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('cabin','hold','deck')),
    issued_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    intent_body TEXT NOT NULL,
    CHECK(issued_at<expires_at),
    FOREIGN KEY(book,selected_rule) REFERENCES carriage_rules(book,rule)
) WITHOUT ROWID;

CREATE TABLE booking_baggage_notes(
    booking TEXT PRIMARY KEY,
    advice TEXT NOT NULL UNIQUE REFERENCES baggage_advices(advice),
    attached_at INTEGER NOT NULL,
    operator_note TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE baggage_review_queue(
    advice TEXT PRIMARY KEY REFERENCES baggage_advices(advice),
    reason TEXT NOT NULL,
    discovered_at INTEGER NOT NULL
) WITHOUT ROWID;
