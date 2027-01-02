"""``PLIST`` writing a date or a time whose ``isoformat()`` holds what a string's writer escapes, read back with
``plistlib`` (#444); ``test_dates_written_from_their_fields`` compares the ``<date>`` text, and
``test_date_keys_and_names_escaped`` compares the file with the one the date's text gives as a string."""

from __future__ import annotations

import datetime
import os
import re
import unittest

import dictdumper
from tests._support import catch_warnings, load_plist, make_tempdir, read_text

#: What the ``isoformat()`` and ``str()`` of the subclasses below return: a quote, a backslash, line breaks and
#: controls, one of which XML forbids.
TEXT = 'at "noon"\\\n\r\x1b[31m\x85\u202e\t'


# CPython's date and time spell str() by the instance's isoformat(), but the pure-Python datetime PyPy runs binds
# date.__str__ and time.__str__ to the base one, so Day and Clock bind their own; a datetime's str() calls
# isoformat() on both.
class Day(datetime.date):
    def isoformat(self) -> str:
        return TEXT

    __str__ = isoformat


class Stamp(datetime.datetime):
    def isoformat(self, sep: str = 'T', timespec: str = 'auto') -> str:
        return TEXT


class Clock(datetime.time):
    def isoformat(self, timespec: str = 'auto') -> str:
        return TEXT

    __str__ = isoformat


class TestPLISTDateFields(unittest.TestCase):
    """A ``<date>`` is built from a date's fields, never from its ``isoformat()``."""

    def setUp(self) -> None:
        self.tmpdir = make_tempdir(self)
        self.path = os.path.join(self.tmpdir, 'out.plist')

    def dump(self, value: dict, name: object = 'block') -> str:
        """Dump ``value`` as block ``name`` and return the file, ignoring the warning of a key PLIST escapes."""
        with catch_warnings(action='ignore', category=UnicodeWarning):
            dictdumper.PLIST(self.path)(value, name=name)
        return read_text(self.path)

    def test_dates_written_from_their_fields(self) -> None:
        """A date and a datetime read back as their instant, and a time's record holds its text as a string of it is
        written (#444)."""
        text = self.dump({'day': Day(2020, 1, 31), 'stamp': Stamp(2020, 1, 31, 20, 15, 10), 'clock': Clock(20, 15)})
        self.assertEqual(re.findall(r'<date>(.*)</date>', text), ['2020-01-31T00:00:00Z', '2020-01-31T20:15:10Z'])
        loaded = load_plist(self.path)['block']
        self.assertEqual([loaded['day'], loaded['stamp']],
                         [datetime.datetime(2020, 1, 31), datetime.datetime(2020, 1, 31, 20, 15, 10)])
        self.assertEqual(self.dump({'clock': Clock(20, 15)}), self.dump({'clock': {'type': 'Clock', 'value': TEXT}}))

    def test_date_keys_and_names_escaped(self) -> None:
        """Such a date as a key at any depth or a block name is spelt by its ``str()``, its ``isoformat()``, and
        escaped as a string key is (#444)."""
        for value in (Day(2020, 1, 31), Stamp(2020, 1, 31, 20, 15, 10), Clock(20, 15)):
            with self.subTest(type=type(value).__mro__[1].__name__):
                self.assertEqual(self.dump({value: {value: 1}}, name=value), self.dump({TEXT: {TEXT: 1}}, name=TEXT))
                self.assertIsInstance(load_plist(self.path), dict)


if __name__ == '__main__':
    unittest.main()
