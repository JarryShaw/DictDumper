"""Property List Dates
=========================

:mod:`dictdumper.utilities.datetime` renders a date in the form a property list
``<date>`` carries.

"""
import datetime

__all__ = ['format_date']


def format_date(value: datetime.date) -> str:
    """Render ``value`` in the property list ``<date>`` format.

    Args:
        value: date to render

    Returns:
        The date as ``YYYY-MM-DDThh:mm:ssZ``, in UTC.

    Raises:
        OverflowError: ``value`` is aware, and its UTC time falls outside the
            years :mod:`datetime` supports

    Notes:
        An aware :obj:`datetime.datetime` is converted to UTC first, as
        :func:`plistlib.dump` does with ``aware_datetime=True``. A naive one is
        rendered as it is, since :func:`plistlib.load` reads a ``<date>`` as
        UTC; converting it would take it as local time instead.

        The format carries whole seconds only, so microseconds on ``value`` are
        discarded; this is the same rendering :func:`plistlib.dump` produces.
        A :obj:`datetime.date` has no time of day and is rendered at midnight.

        The fields are formatted rather than passed through
        :meth:`~datetime.date.strftime` because ``%Y`` is not guaranteed to be
        zero padded, and the reader requires a four digit year.

    .. versionchanged:: 1.0.0

       An aware value is converted to UTC (:issue:`206`).

    """
    if isinstance(value, datetime.datetime):
        # aware as datetime defines it: a tzinfo giving no offset leaves it naive
        if value.utcoffset() is not None:
            value = value.astimezone(datetime.UTC)
        clock = (value.hour, value.minute, value.second)
    else:
        clock = (0, 0, 0)
    hour, minute, second = clock
    return f'{value.year:04d}-{value.month:02d}-{value.day:02d}T{hour:02d}:{minute:02d}:{second:02d}Z'
