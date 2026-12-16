import pytest

from triggers import trigger


@pytest.mark.parametrize("said, expected", [
    ("Hey, open YouTube.", "open youtube"),
    ("Hey open YouTube", "open youtube"),
    ("Hey Jarvis, pause the video.", "pause the video"),
    ("Hey Island, next song", "next song"),
    ("Jarvis, next song", "next song"),
    ("Hey, what's the dollar rate?", "what's the dollar rate"),
    ("Hay, scroll down.", "scroll down"),
    ("Hey, work mode.", "work mode"),
    ("Hey, remind me in 10 minutes to stretch", "remind me in 10 minutes to stretch"),
])
def test_acts_on_hey_commands(said, expected):
    assert trigger(said, None) == expected


@pytest.mark.parametrize("said", ["Hey.", "Hey Jarvis.", "Hey Island!"])
def test_bare_wake_phrase_waits_for_the_command(said):
    assert trigger(said, None) == ""


@pytest.mark.parametrize("said", [
    "Hey guys, welcome back to my channel.",
    "Hey, what's up guys?",
    "Hey mom, I'm coming.",
    "Open YouTube.",
    "I said hey to him",
])
def test_ignores_chatter(said):
    assert trigger(said, None) is None


def test_after_strong_wake_anything_counts():
    assert trigger("Mom, where is my phone?", "strong") == "mom, where is my phone"


def test_after_bare_hey_only_commands_count():
    assert trigger("Mom, where is my phone?", "weak") is None
    assert trigger("Open YouTube.", "weak") == "open youtube"
