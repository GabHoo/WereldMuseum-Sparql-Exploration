"""
Tests for the chat assistant (modules/curation_assistant.py), the thesaurus
terms it is given (modules/concept_matching/neighbourhood.py) and the
OpenAI-style chat model's errors (modules/chat_model/openai_compatible.py).
No model, endpoint or network needed.

Run: python -m pytest tests/
"""
from types import SimpleNamespace

import httpx
import openai
import pytest

from modules.base import ChatModel, ChatModelError
from modules.chat_model.nebula import NebulaChatModel
from modules.chat_model.openai_compatible import OpenAICompatibleChatModel
from modules.concept_matching.neighbourhood import ThesaurusNeighbourhood
from modules.curation_assistant import MAX_ITEMS, SYSTEM_PROMPT, CurationAssistant

# A tiny thesaurus: {uri: {parent, labels}}, shaped like the real one.
_ROWS = {
    "obj":        ("", "Objecttrefwoord"),
    "kl-functie": ("obj", "kleding naar functie"),          # a grouping node
    "maskers":    ("kl-functie", "maskers (kleding)"),
    "rouwkl":     ("kl-functie", "rouwkleding"),
    "uniformen":  ("kl-functie", "uniformen"),
    "m-vorm":     ("maskers", "maskers naar vorm"),          # a grouping node
    "helmm":      ("m-vorm", "helmmaskers"),
    "dansm":      ("maskers", "dansmaskers"),
    "geo":        ("", "Geografische Herkomst"),
    "guinee":     ("geo", "Guinee-kust"),
    "ghana":      ("guinee", "Ghana"),
    "togo":       ("guinee", "Togo"),
    "accra":      ("ghana", "Accra"),
    "fc":         ("", "Functie en Context"),
    "rites":      ("fc", "rites de passage"),
    "begrafenis": ("rites", "begrafenis"),
    "rouwrit":    ("rites", "rouwritueel"),
}
THESAURUS = {uri: {"parent": parent, "labels": [label]} for uri, (parent, label) in _ROWS.items()}


def _item(title, **uris):
    return {"id": title, "title": title, "properties": {"title": title, **uris}}


class FakeModel(ChatModel):
    def __init__(self, answer="Search: kralen, Ghana."):
        self.answer, self.messages = answer, None

    def chat(self, messages):
        self.messages = messages
        return self.answer


# ── ThesaurusNeighbourhood ────────────────────────────────────────────────────

def test_features_come_from_the_top_category():
    n = ThesaurusNeighbourhood(THESAURUS)
    assert [n.feature(u) for u in ("helmm", "accra", "rouwrit")] == ["type", "place", "context"]
    assert n.feature("not-there") is None


def test_grouping_nodes_are_skipped_and_top_categories_are_no_terms():
    n = ThesaurusNeighbourhood(THESAURUS)
    assert n.broader("maskers") is None                  # above "kleding naar functie" is the top category
    assert n.broader("ghana") == "guinee"
    assert n.narrower("maskers") == ["dansm", "helmm"]    # "maskers naar vorm" replaced by its children
    assert n.related("maskers") == ["rouwkl", "uniformen"]


def test_describe_lists_the_concepts_in_play_with_their_neighbours():
    n = ThesaurusNeighbourhood(THESAURUS)
    text = n.describe(searched=["ghana"], kept=["ghana", "maskers", "maskers"],
                      description="Funerals: begrafenis en rouw")
    assert "- maskers (kleding) [2 kept] | narrower: dansmaskers, helmmaskers; related: rouwkleding, uniformen" in text
    assert "- Ghana [searched, 1 kept] | broader: Guinee-kust; narrower: Accra; related: Togo" in text
    assert text.index("Types:") < text.index("Places and cultures:")
    assert "Themes matching words of the description: begrafenis, rouwritueel" in text
    assert n.describe([], []) == ""


# ── CurationAssistant ─────────────────────────────────────────────────────────

def test_the_model_gets_the_system_prompt_the_context_and_the_question():
    model = FakeModel()
    assistant = CurationAssistant(model, "title,type", thesaurus=ThesaurusNeighbourhood(THESAURUS))
    reply = assistant.reply(
        "What next?", [_item("Masker", type=["maskers (kleding)"], type_uris=["maskers"])],
        "Funerals in Ghana", keywords="maskers, Ghana",
        concepts=[{"label": "Ghana", "uri": "ghana", "feature": "place"},
                  {"label": "begrafenis", "uri": "begrafenis", "feature": "context"}],
        negatives=[_item("Uniform")])
    assert reply == "Search: kralen, Ghana."
    system, user = model.messages
    assert system == {"role": "system", "content": SYSTEM_PROMPT}
    content = user["content"]
    assert content.startswith("Exhibition description: Funerals in Ghana")
    assert "Current search: maskers, Ghana\nMatched thesaurus concepts: Ghana (place), begrafenis (theme)" in content
    assert "Kept objects (1):\n1. Masker · maskers (kleding)" in content
    assert "Marked not relevant (1): Uniform" in content
    assert "Thesaurus terms near the search" in content and "- Ghana [searched]" in content
    assert content.endswith("Curator: What next?")


def test_long_selections_are_cut_and_empty_inputs_are_said():
    assistant = CurationAssistant(FakeModel(), "title")
    text = assistant.context([_item(f"o{i}") for i in range(MAX_ITEMS + 5)])
    assert f"{MAX_ITEMS}. o{MAX_ITEMS - 1}" in text and "(and 5 more)" in text
    assert "No description yet." in text and "No search yet." in text
    assert "Thesaurus terms" not in text                   # no thesaurus given
    assert "No objects kept yet." in assistant.context([])


def test_history_is_sent_as_alternating_turns():
    model = FakeModel()
    CurationAssistant(model, "title").reply("And now?", [], history=[
        {"role": "assistant", "text": "an answer whose question fell out"},
        {"role": "user", "text": "a"}, {"role": "user", "text": "b"},   # joined
        {"role": "assistant", "text": "c"},
        {"role": "error", "text": "ignored"},
        {"role": "user", "text": "a question that failed"},            # no answer: dropped
    ])
    roles = [m["role"] for m in model.messages]
    assert roles == ["system", "user", "assistant", "user"]
    assert model.messages[1]["content"] == "a\n\nb"


# ── OpenAICompatibleChatModel ─────────────────────────────────────────────────

def _with_client(model, create):
    model._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return model


def _answer(content, finish_reason="stop"):
    def create(**kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content),
                                                        finish_reason=finish_reason)])
    return create


def test_a_missing_key_names_the_setting_to_fix():
    with pytest.raises(ChatModelError, match="CHAT_API_KEY"):
        OpenAICompatibleChatModel(model="gpt-4o-mini").chat([])            # OpenAI needs a key
    with pytest.raises(ChatModelError, match="NEBULA_API_KEY"):
        NebulaChatModel(api_key="").chat([])
    local = OpenAICompatibleChatModel(model="llama3.1", base_url="http://localhost:11434/v1")
    assert local._client is not None                                        # a local server needs none


def test_reasoning_is_removed_and_an_empty_answer_is_an_error():
    model = OpenAICompatibleChatModel(model="m", base_url="http://localhost:1/v1")
    assert _with_client(model, _answer("<think>hmm</think>\nSearch: x")).chat([]) == "Search: x"
    with pytest.raises(ChatModelError, match="token limit"):
        _with_client(model, _answer("<think>cut off before the answer", "length")).chat([])


def test_a_timeout_becomes_a_readable_error():
    def create(**kwargs):
        raise openai.APITimeoutError(request=httpx.Request("POST", "http://localhost:1/v1/chat/completions"))
    model = OpenAICompatibleChatModel(model="m", base_url="http://localhost:1/v1", timeout=5)
    with pytest.raises(ChatModelError, match="did not answer within 5 s"):
        _with_client(model, create).chat([])
