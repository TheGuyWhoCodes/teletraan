from teletraan.providers.json_tools import JsonProvider
from teletraan.search.engine import match_commands
from teletraan.search.provider import Provider
from teletraan.search.types import Command


class Media(Provider):
    name = "media"
    title = "Media"

    def commands(self):
        return [
            Command("next", "Next Track", lambda: None, keywords=("skip", "forward")),
            Command("prev", "Previous Track", lambda: None, keywords=("back",)),
        ]


def titles(query, provider):
    results = sorted(match_commands(query, provider), key=lambda r: -r.score)
    return [r.title for r in results]


def test_matches_title():
    assert titles("next", Media())[0] == "Next Track"


def test_matches_keyword():
    assert titles("skip", Media()) == ["Next Track"]


def test_matches_provider_plus_title():
    assert titles("media prev", Media()) == ["Previous Track"]


def test_no_match():
    assert titles("firefox", Media()) == []


def test_pasted_text_does_not_match_commands():
    assert titles("x" * 500, Media()) == []


def test_results_carry_the_command():
    (r,) = [r for r in match_commands("next", Media()) if r.title == "Next Track"]
    assert r.kind == "Command"
    assert r.id == "cmd:media.next"
    assert isinstance(r.payload, Command)


def test_json_commands_found_by_name_and_synonyms():
    assert titles("format json", JsonProvider())[0] == "Format JSON in Clipboard"
    assert titles("prettify", JsonProvider()) == ["Format JSON in Clipboard"]
    assert titles("lint", JsonProvider()) == ["Validate JSON in Clipboard"]
    assert titles("json minify", JsonProvider())[0] == "Minify JSON in Clipboard"
