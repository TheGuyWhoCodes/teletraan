import json

from teletraan.providers.json_tools import (
    JsonProvider, format_json, looks_like_json, minify_json, parse_json,
)
from teletraan.search.matching import RECOGNIZED


def never():
    return False


def test_valid_json():
    p = parse_json('{"b": 1, "a": [1, 2]}')
    assert p.ok and not p.fixes
    assert format_json(p.value) == '{\n  "b": 1,\n  "a": [\n    1,\n    2\n  ]\n}'
    assert format_json(p.value, sort_keys=True).index('"a"') < format_json(p.value, sort_keys=True).index('"b"')
    assert minify_json(p.value) == '{"b":1,"a":[1,2]}'


def test_unicode_is_kept():
    assert minify_json(parse_json('{"name": "Zoë"}').value) == '{"name":"Zoë"}'


def test_error_has_position():
    p = parse_json('{\n  "a": 1\n  "b": 2\n}')
    assert not p.ok
    assert p.error.startswith("Line 3, column 3:")


def test_repairs_trailing_commas():
    p = parse_json('{"a": [1, 2,], }')
    assert p.ok and p.fixes == ["trailing commas"]
    assert p.value == {"a": [1, 2]}


def test_repairs_python_dicts():
    p = parse_json("{'a': True, 'b': None}")
    assert p.ok and p.fixes
    assert json.loads(minify_json(p.value)) == {"a": True, "b": None}


def test_python_repair_never_runs_code():
    assert not parse_json("{'a': __import__('os').getcwd()}").ok


def test_detection():
    assert looks_like_json('  {"a": 1}')
    assert looks_like_json("[1, 2]")
    assert not looks_like_json("firefox")
    assert not looks_like_json("123")


def test_pasted_json_ranks_first():
    rows = JsonProvider().search('{"a": 1, "b": 2}', never)
    assert [r.title for r in rows] == ["Format JSON", "Minify JSON", "Sort Keys & Format JSON"]
    assert rows[0].score == RECOGNIZED
    assert "object, 2 keys" in rows[0].subtitle


def test_pasted_invalid_json_shows_error():
    rows = JsonProvider().search('{"a": 1 "b": 2}', never)
    assert len(rows) == 1 and rows[0].title == "Invalid JSON"
    assert "column" in rows[0].subtitle


def test_not_json_returns_nothing():
    assert JsonProvider().search("format json", never) == []
