"""Public baggage queries, harbour administration and booking-desk actions."""
from domain import advice, book, inquiry, policies, routes, wording

ALL = ("viewer","operator","admin")
DESK = ("operator","admin")
AUTHORITY = ("admin",)

OPERATIONS = {
    "register-terminal":(routes.register_terminal,AUTHORITY),
    "revise-ferry-line":(routes.revise_line,AUTHORITY),
    "suspend-ferry-line":(routes.suspend,AUTHORITY),
    "add-sailing":(routes.add_sailing,DESK),
    "list-sailings":(routes.list_routes,ALL),
    "open-baggage-book":(book.open_book,DESK),
    "review-baggage-book":(book.review,DESK),
    "release-baggage-book":(book.publish,AUTHORITY),
    "baggage-book-timeline":(book.book_timeline,ALL),
    "edit-baggage-alias":(wording.put_term,DESK),
    "remove-baggage-alias":(wording.remove_term,DESK),
    "record-bulky-item":(inquiry.record_observation,DESK),
    "edit-carriage-rule":(policies.put_rule,AUTHORITY),
    "remove-carriage-rule":(policies.remove_rule,AUTHORITY),
    "rewrite-baggage-input":(advice.inspect,ALL),
    "issue-baggage-ruling":(advice.issue,ALL),
    "attach-baggage-ruling":(advice.attach,DESK),
    "baggage-ruling-rechecks":(advice.rechecks,DESK),
}

NO_REPLAY = frozenset({
    "list-sailings","review-baggage-book","baggage-book-timeline","rewrite-baggage-input",
    "issue-baggage-ruling","attach-baggage-ruling","baggage-ruling-rechecks",
})
worker_once = advice.refresh_queue
