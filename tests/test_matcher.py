import pytest

from dealwatch.matcher import match_keywords


@pytest.mark.parametrize(
    ("post", "keywords", "expected"),
    [
        ({"title": "gEMINI pRO trial"}, ["Gemini", "Pro"], ["Gemini", "Pro"]),
        ({"title": "免费体验，今天薅羊毛"}, ["免费", "羊毛"], ["免费", "羊毛"]),
        ({"title": "New offer", "snippet": "Google AI Ultra FREE"}, ["Google AI", "free", "Ultra"], ["Google AI", "free", "Ultra"]),
        ({"title": "Keyboard discussion"}, ["Gemini", "免费"], []),
        ({"title": "STRASSE"}, ["Straße"], ["Straße"]),
        ({"title": "Something", "snippet": None}, ["", "free"], []),
    ],
)
def test_keyword_matching(post, keywords, expected):
    assert match_keywords(post, keywords) == expected
