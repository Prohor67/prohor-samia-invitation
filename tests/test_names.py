import pytest

from names import MAX_NAME, InvalidText, clean_display_name, clean_message, normalize_name


@pytest.mark.parametrize("typed", [
    "Prohor", "PROHOR", "prohor", "  Prohor ", "Pro-hor", "Prohor123", "P r o h o r",
    "Prohor!\n", "Ｐｒｏｈｏｒ", "Pro\u200dhor", "\x00Prohor",
])
def test_variants_match(typed):
    assert normalize_name(typed) == "prohor"


@pytest.mark.parametrize("one, two", [
    ("José", "JOSE\u0301"), ("Straße", "STRASSE"), ("প্রহর", " প্রহর১ "), ("য়াসিন", "য\u09bcাসিন"),
])
def test_unicode_matches(one, two):
    assert normalize_name(one) == normalize_name(two)


def test_marks_are_kept():
    assert normalize_name("José") != normalize_name("Jose")
    assert normalize_name("মিনা") != normalize_name("মনা")


@pytest.mark.parametrize("typed", [None, "", "   ", "123", "!!!", "🎉", "\u0301", "\ud800"])
def test_no_letters_is_rejected(typed):
    with pytest.raises(InvalidText):
        normalize_name(typed)


def test_length_limit():
    assert normalize_name("a" * MAX_NAME)
    with pytest.raises(InvalidText):
        normalize_name("a" * (MAX_NAME + 1))


def test_display_name_is_one_word():
    assert clean_display_name("  ProHor ") == "ProHor"
    with pytest.raises(InvalidText):
        clean_display_name("Two Words")


def test_message_keeps_paragraphs():
    assert clean_message(" One\r\n\r\nTwo\x00\ud800 ") == "One\n\nTwo"
    with pytest.raises(InvalidText):
        clean_message(" \n ")
