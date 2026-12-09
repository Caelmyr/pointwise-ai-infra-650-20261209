"""Validate and repeat a captured publication exchange."""
from dataclasses import dataclass
from itertools import zip_longest

from ..dataset import Summary
from ..io import Invalid, decode, fields, lines, token


@dataclass(frozen=True, slots=True)
class Frame:
    number: int
    value: dict


def frames(stream):
    for number, line in enumerate(lines(stream), start=1):
        frame = decode(line)
        if type(frame) is not dict:
            raise Invalid(f'transcript_frame:{number}')
        yield Frame(number, frame)


def recorded_views(stream):
    for frame in frames(stream):
        if 'public' not in frame.value:
            continue
        view = fields(frame.value, ('snapshot', 'public'), f'view_fields:{frame.number}')
        if type(view['public']) is not list:
            raise Invalid(f'view_rows:{frame.number}')
        rows = [Summary.from_json(item) for item in view['public']]
        snapshot = token(view['snapshot'], 'snapshot_label')
        if any(row.snapshot != snapshot for row in rows):
            raise Invalid(f'view_snapshot:{frame.number}')
        if len({row.name for row in rows}) != len(rows):
            raise Invalid(f'view_names:{frame.number}')
        yield view


def compare(expected_stream, actual_stream):
    """Report each differing output record without assuming key or line order."""
    for index, (expected, actual) in enumerate(zip_longest(frames(expected_stream), frames(actual_stream)), 1):
        if expected == actual:
            continue
        if expected is None:
            yield {'line': index, 'kind': 'extra_reply', 'actual': actual.value}
        elif actual is None:
            yield {'line': index, 'kind': 'missing_reply', 'expected': expected.value}
        else:
            yield {'line': index, 'kind': 'different_reply', 'expected': expected.value, 'actual': actual.value}
