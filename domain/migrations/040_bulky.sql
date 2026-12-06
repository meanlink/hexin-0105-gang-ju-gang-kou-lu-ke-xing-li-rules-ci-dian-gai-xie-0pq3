CREATE TABLE bulky_item_counts(
    counter TEXT NOT NULL,
    item TEXT NOT NULL CHECK(item IN ('case','bike','camp-kit','sports-gear')),
    observed INTEGER NOT NULL DEFAULT 0 CHECK(observed>=0),
    PRIMARY KEY(counter,item)
) WITHOUT ROWID;
