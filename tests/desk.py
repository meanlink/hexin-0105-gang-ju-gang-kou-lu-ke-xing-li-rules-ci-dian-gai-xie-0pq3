"""Shared test fixtures for a real isolated SQLite harbour desk."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from domain import advice, book, seed
from runtime.storage import connect


class DeskTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name)/"desk.sqlite3"
        self.conn = connect(self.database)
        self.addCleanup(self.conn.close)
        seed.seed(self.conn)
        self.conn.commit()

    def read(self,fixture="case",**changes):
        return advice.inspect(self.conn,seed.passenger(fixture,**changes))

    def issue(self):
        response = advice.issue(self.conn,seed.passenger())
        self.assertEqual(response["state"],"permitted",response)
        return response

    def bind(self,ruling,**alter):
        return advice.attach(self.conn,{"advice":ruling["advice"],"counter":"EAST-PIER",
            "booking":"BOOK-PASSENGER-17","operator_note":"Reviewed by the East booking desk",**alter})

    def draft(self,key="BOOK-TWO"):
        return book.open_book(self.conn,{"book":key,"base":"BAGGAGE-ONE"})
