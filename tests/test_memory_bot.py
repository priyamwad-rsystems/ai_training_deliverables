from memory_bot.pii import contains_pii
from memory_bot.summarizer import format_transcript, should_summarize


def test_pii_blocks_email():
    assert contains_pii("Contact me at buyer@example.com") == "email"


def test_pii_blocks_customer_name():
    assert contains_pii("Send the OTIF pack to Lakeside HVAC") == "customer_name"


def test_pii_allows_warehouse():
    assert contains_pii("My default warehouse is WH-EAST") is None


def test_should_summarize_uses_token_budget(monkeypatch):
    monkeypatch.setattr("memory_bot.summarizer.count_tokens", lambda text: 2500)
    messages = [{"role": "user", "content": "hi"}]
    assert should_summarize(messages, None) is True


def test_format_transcript_includes_summary():
    text = format_transcript([{"role": "user", "content": "x"}], "Earlier we chose WH-EAST.")
    assert "WH-EAST" in text
    assert "Earlier summary" in text