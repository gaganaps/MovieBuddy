from pathlib import Path
from types import SimpleNamespace

from src.generator import (
    GROQ_MODEL,
    MAX_TOKENS,
    SYSTEM_PROMPT,
    TEMPERATURE,
    generate_response,
)
from src.retriever import retrieve

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "data" / "chroma"
LOOKUP_PATH = ROOT / "data" / "processed" / "titles_lookup.json"


class _DummyCompletions:
    def __init__(self):
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Grounded recommendation from RETRIEVED_PICKS."
                    )
                )
            ]
        )


class _DummyGroqClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=_DummyCompletions())


def test_model_parameters_and_system_prompt():
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert TEMPERATURE == 0.2
    assert MAX_TOKENS == 500
    assert "RETRIEVED_PICKS" in SYSTEM_PROMPT
    assert "3,000-title dataset" in SYSTEM_PROMPT


def test_generate_with_mocked_groq_for_matched_and_zero_match():
    client = _DummyGroqClient()
    q1 = "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    r1 = retrieve(q1, CHROMA_DIR, LOOKUP_PATH, top_k=5)
    out1 = generate_response(q1, r1, client=client)

    assert out1["source"] == "groq"
    assert out1["model"] == "openai/gpt-oss-20b"
    assert out1["temperature"] == 0.2
    assert out1["max_tokens"] == 500
    assert client.chat.completions.last_kwargs["model"] == "openai/gpt-oss-20b"
    assert client.chat.completions.last_kwargs["temperature"] == 0.2
    assert client.chat.completions.last_kwargs["max_tokens"] == 500
    assert len(out1["picks"]) == 5

    q2 = "Kannada horror series from 1980s free to watch on Netflix"
    r2 = retrieve(q2, CHROMA_DIR, LOOKUP_PATH, top_k=5)
    out2 = generate_response(q2, r2, client=client)
    assert out2["picks"] == []
    assert '"RETRIEVED_PICKS": []' in client.chat.completions.last_kwargs["messages"][1]["content"]
