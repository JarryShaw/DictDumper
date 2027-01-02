"""Shared Utilities
======================

:mod:`dictdumper.utilities` holds what the dumpers share, and imports nothing
from :mod:`dictdumper` outside itself (:issue:`183`):

========================================= ==========================================
Module                                    Holds
========================================= ==========================================
:mod:`~dictdumper.utilities.exceptions`   user-defined exceptions
:mod:`~dictdumper.utilities.warnings`     user-defined warnings
:mod:`~dictdumper.utilities.escape`       escaping text for JSON and XML
:mod:`~dictdumper.utilities.encoding`     the record an encoder returns
:mod:`~dictdumper.utilities.spelling`     the text of a key, a number or a record
:mod:`~dictdumper.utilities.datetime`     property list dates
:mod:`~dictdumper.utilities.io`           the in-memory record of a block
:mod:`~dictdumper.utilities.textwrap`     tree-view indentation
:mod:`~dictdumper.utilities.registry`     the dumpers by the name of their format
:mod:`~dictdumper.utilities.compat`       what a Python newer than 3.8 adds
========================================= ==========================================

"""

from __future__ import annotations
