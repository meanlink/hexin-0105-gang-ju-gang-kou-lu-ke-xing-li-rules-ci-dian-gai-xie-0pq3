CREATE TABLE carriage_rules(
    book TEXT NOT NULL REFERENCES policy_books(book),
    rule TEXT NOT NULL,
    item TEXT NOT NULL CHECK(item IN ('case','bike','camp-kit','sports-gear')),
    jurisdiction TEXT NOT NULL,
    carrier TEXT NOT NULL,
    vessel_class TEXT NOT NULL CHECK(vessel_class IN ('any','shuttle','roamer','freighter')),
    line_scope TEXT NOT NULL,
    first_day TEXT NOT NULL,
    until_day TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('deny','cabin','hold','deck')),
    fold_condition TEXT NOT NULL CHECK(fold_condition IN ('any','folded','open')),
    max_weight_g INTEGER NOT NULL CHECK(max_weight_g>0),
    max_long_mm INTEGER NOT NULL CHECK(max_long_mm>0),
    max_middle_mm INTEGER NOT NULL CHECK(max_middle_mm>0),
    max_short_mm INTEGER NOT NULL CHECK(max_short_mm>0),
    max_pieces INTEGER NOT NULL CHECK(max_pieces BETWEEN 1 AND 12),
    reason TEXT NOT NULL,
    PRIMARY KEY(book,rule),
    CHECK(first_day<until_day),
    CHECK(max_long_mm>=max_middle_mm AND max_middle_mm>=max_short_mm)
) WITHOUT ROWID;

CREATE INDEX carriage_item_search ON carriage_rules(book,item,jurisdiction,carrier,vessel_class,line_scope);
