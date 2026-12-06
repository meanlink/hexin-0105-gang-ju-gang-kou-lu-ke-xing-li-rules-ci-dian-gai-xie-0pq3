"""Yes/no inquiry tree for an unresolved generic "big item" phrase.

A generic phrase (Chinese 大件 / English big item) names no concrete category,
so the rewrite interface must disambiguate with one yes/no question at a time.
Questions are ordered by this counter's own observed category frequency: the
commonest category is asked first so most travellers settle on a single answer,
and the rarest travellers still get the shallowest possible worst-case path.

Every question carries the digest of the signed rulebook that produced it.
A late answer is only accepted against that exact digest, so once the rulebook
is re-issued the old question is void and a stale answer can never remove a
meaning introduced by the new edition.
"""
from domain.fields import ITEMS, YES, NO, choice, code, fail, number, text

ITEM_LABELS = {
    "case": {"en": "a wheeled suitcase", "zh": "拉杆箱"},
    "bike": {"en": "a bicycle", "zh": "单车"},
    "camp-kit": {"en": "a camping tent", "zh": "帐篷"},
    "sports-gear": {"en": "sports equipment (a racket set)", "zh": "球拍"},
}


def record_observation(conn, body, role=None):
    """Add one counter observation of a resolved big-item category."""
    counter = code(body, "counter")
    item = choice(body, "item", ITEMS)
    count = number(body, "observed", 0, 1_000_000)
    conn.execute(
        "INSERT INTO bulky_item_counts(counter,item,observed) VALUES(?,?,?) "
        "ON CONFLICT(counter,item) DO UPDATE SET observed=bulky_item_counts.observed+excluded.observed",
        (counter, item, count),
    )
    return {"counter": counter, "item": item,
            "observed": frequencies(conn, counter).get(item, 0)}


def frequencies(conn, counter):
    return {row["item"]: row["observed"] for row in conn.execute(
        "SELECT item,observed FROM bulky_item_counts WHERE counter=?", (counter,))}


def ordered_candidates(conn, counter):
    """Categories still worth asking about, most observed at this counter first."""
    seen = frequencies(conn, counter)
    return sorted(ITEMS, key=lambda item: (-seen.get(item, 0), item))


def question_payload(conn, counter, digest, candidates=None):
    """Build the single next yes/no question for the remaining candidates."""
    remaining = list(candidates) if candidates is not None else ordered_candidates(conn, counter)
    if not remaining:
        fail("No big-item category remains to ask about", "bulky_candidates_empty", 409)
    head = remaining[0]
    return {
        "state": "bulky_question",
        "question_id": head,
        "book_digest": digest,
        "candidates": remaining,
        "yes": head,
        "no": remaining[1:],
        "ask": {
            "en": f"Is it {ITEM_LABELS[head]['en']}? Please answer yes or no.",
            "zh": f"请问是{ITEM_LABELS[head]['zh']}吗？请回答“是”或“否”。",
        },
    }


def open_inquiry(conn, counter, digest):
    return question_payload(conn, counter, digest)


def _boolean(body):
    answer = text(body, "answer", low=1, high=10)
    normalized = answer.strip().casefold()
    if normalized in YES:
        return True
    if normalized in NO:
        return False
    fail("answer must be a yes/no value", "bulky_answer_invalid", 400)


def apply_answer(conn, body, active_digest):
    """Validate one yes/no answer against the question that was actually issued.

    The candidate list and digest echo the question the counter is answering.
    The digest check voids questions from a superseded rulebook before any
    category meaning can be eliminated.
    """
    counter = code(body, "counter")
    digest = text(body, "book_digest", low=16, high=80)
    if digest != active_digest:
        fail("The question came from a superseded rulebook; ask the question again",
             "bulky_question_superseded", 409)
    asked = choice(body, "question_id", ITEMS)
    candidates = body.get("candidates")
    if not isinstance(candidates, list) or not candidates or any(
        not isinstance(item, str) for item in candidates
    ):
        fail("candidates must echo the issued question as a non-empty list",
             "bulky_candidates_invalid", 400)
    if any(item not in ITEMS for item in candidates):
        fail("candidates contains an unknown baggage category",
             "bulky_candidates_invalid", 400)
    if asked != candidates[0]:
        fail("question_id does not match the head of the issued candidate list",
             "bulky_question_mismatch", 409)
    is_yes = _boolean(body)
    if is_yes:
        return asked, candidates
    remaining = candidates[1:]
    if not remaining:
        fail("Every big-item category was ruled out; restart the inquiry",
             "bulky_candidates_exhausted", 409)
    return None, remaining
