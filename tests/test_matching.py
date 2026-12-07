from teletraan.search.matching import abbreviation_score, best_score, score_name


def test_tiers_are_ordered():
    exact = score_name("firefox", "firefox")
    no_ext = score_name("notes", "notes.md")
    prefix = score_name("fire", "firefox")
    word = score_name("fox", "fire fox")
    inner = score_name("efo", "firefox")
    words = score_name("tele sum", "summary of teletraan")
    assert exact > no_ext > prefix > word > inner > words > 0


def test_shorter_names_win_ties():
    assert score_name("note", "notes.md") > score_name("note", "notes-from-the-long-meeting.md")


def test_no_match():
    assert score_name("xyz", "firefox") == 0
    assert best_score("xyz", "firefox") == 0


def test_initials_and_letters_in_order():
    assert abbreviation_score("vsc", "visual studio code") == 82
    assert abbreviation_score("spt", "spotify") > 0
    assert abbreviation_score("tps", "spotify") == 0
    assert best_score("spt", "spotify") == abbreviation_score("spt", "spotify")
