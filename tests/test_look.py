import pytest

import look as L


@pytest.mark.parametrize("said", [
    "what's this error on my screen", "explain what's on my screen", "what is on the screen",
    "read the text on my screen", "what's on my whole screen", "help me with this screen",
])
def test_screen_questions(said):
    assert L.is_screen_question(said)


@pytest.mark.parametrize("said", ["full screen", "exit full screen", "take a screenshot", "lock the screen",
                                  "what's the gold rate", "explain this"])
def test_not_screen_questions(said):
    assert not L.is_screen_question(said)


@pytest.mark.parametrize("said, kind", [
    ("summarise this page", "summary"), ("summarize the article", "summary"), ("tldr this page", "summary"),
    ("what's this page about", "summary"), ("read this page for me", "summary"),
    ("what does this page say about pricing", "question"), ("how do i install it according to this page", "question"),
    ("summarize this", None), ("open the page", None), ("send this page to my phone", None),
])
def test_page_intent(said, kind):
    assert L.page_intent(said) == kind


def test_html_text_keeps_content_and_drops_chrome():
    page = """<html><head><title>My Post</title><style>p{}</style></head><body>
      <nav>Home About</nav><header>Logo</header>
      <article><h1>Hello</h1><p>First &amp; best paragraph.</p><script>evil()</script><p>Second.</p></article>
      <footer>Copyright</footer></body></html>"""
    title, text = L.html_text(page)
    assert title == "My Post"
    assert "First & best paragraph." in text and "Second." in text
    for junk in ("Home About", "Logo", "evil", "Copyright", "p{}"):
        assert junk not in text


def test_screenshot_file_is_removed(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))

    def fake_run(cmd, **kw):
        open(cmd[-1], "wb").write(b"\xff\xd8jpeg")

    monkeypatch.setattr(L.subprocess, "run", fake_run)
    assert L.screenshot() == b"\xff\xd8jpeg"
    assert list(tmp_path.iterdir()) == []
