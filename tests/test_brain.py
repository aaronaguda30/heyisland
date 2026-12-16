import brain


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


def test_currency_conversion(monkeypatch):
    monkeypatch.setattr(brain.httpx, "get", lambda url, timeout: FakeResponse({"rates": {"INR": 90.0, "EUR": 0.9}}))
    assert brain.currency("what's the dollar rate", "INR") == "1 USD = ₹90.00 right now (open.er-api.com)."
    assert brain.currency("convert 10 dollars to euro", "INR") == "10 USD = €9.00 right now (open.er-api.com)."


def test_not_a_currency_question():
    assert brain.currency("what's the weather", "INR") is None


def test_live_questions_are_detected():
    assert brain.LIVE_WORDS.search("what's the current gold rate")
    assert brain.LIVE_WORDS.search("india score")
    assert not brain.LIVE_WORDS.search("explain what a black hole is")


def test_answer_without_a_key_explains_what_to_do(monkeypatch):
    monkeypatch.setattr(brain, "groq_key", lambda: None)
    text, source = brain.Brain().answer("who wrote hamlet")
    assert "GROQ_API_KEY" in text
