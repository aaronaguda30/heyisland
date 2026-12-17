import control

LOG = """07:23:12 loading models...
07:23:14 ready
07:26:20 ignored speech (7 words)
07:30:01 heard: 'Hey.' -> ''
07:30:05 heard: 'Hey, pause.' -> 'pause'
07:30:05 done: Paused.
07:31:00 heard: "Hey, what's the gold rate?" -> "what's the gold rate"
07:31:03 answer (web): 24K gold is ₹1,25,351 per 10 g.
07:32:00 heard: 'Hey, open my xyzzy.' -> 'open my xyzzy'
07:32:00 failed: Couldn't find a file called "xyzzy".
07:33:00 heard: 'Hey, write a commit message.' -> 'write a commit message'
07:33:00 running in background: write a commit message
07:34:00 heard: 'hey guys welcome back' -> None
"""


def test_parse_history_newest_first_and_skips_ignored():
    h = control.parse_history(LOG)
    assert [x["cmd"] for x in h] == ["write a commit message", "open my xyzzy", "what's the gold rate", "pause"]
    assert [x["kind"] for x in h] == ["background", "fail", "answer", "done"]
    assert h[2]["result"].startswith("24K gold")
    assert h[1]["result"] == 'Couldn\'t find a file called "xyzzy".'


def test_parse_history_empty():
    assert control.parse_history("") == []
