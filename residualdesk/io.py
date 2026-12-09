"""Small UTF-8 JSON interface shared by the producer and the publication desk."""
import json


class Invalid(ValueError):
    """A request failed validation before any publication took effect."""


def decode(line):
    def object_pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise Invalid('duplicate_field')
        return result

    def reject_constant(_):
        raise Invalid('invalid_json_number')

    try:
        return json.loads(line, object_pairs_hook=object_pairs, parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as error:
        raise Invalid('invalid_json') from error


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n'


def lines(stream):
    for line in stream:
        if line.strip():
            yield line


def fields(row, names, error='invalid_fields'):
    if type(row) is not dict or row.keys() != set(names):
        raise Invalid(error)
    return row


def token(value, error):
    if type(value) is not str or not value or not value.isprintable():
        raise Invalid(error)
    return value


def integer(value, error):
    if type(value) is not int:
        raise Invalid(error)
    return value
