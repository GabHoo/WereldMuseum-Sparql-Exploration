# Chat models: plugging in a language model

The curation assistant (the chat under the selection) works with any language model. It only suggests: new searches, thesaurus terms and perspectives. It runs no queries and calls no tools ([`modules/curation_assistant.py`](../curation_assistant.py), `DESIGN.md` §8.2). The model is chosen with `CHAT_MODEL` in `.env`; leave it blank to hide the chat.

## Three ways in

**1. Any service with an OpenAI-style API: `.env` only.** Most services and local servers have one.

```
CHAT_MODEL=openai_compatible
CHAT_BASE_URL=http://localhost:11434/v1    # where the API lives (below); empty = OpenAI
CHAT_API_KEY=                               # empty for a local server
CHAT_MODEL_NAME=llama3.1:8b                 # the name the service uses
CHAT_TIMEOUT=90                             # seconds without an answer (optional)
CHAT_MAX_TOKENS=1024                        # longest answer (optional)
```

| Service | `CHAT_BASE_URL` | `CHAT_MODEL_NAME`, e.g. |
|---|---|---|
| Ollama (local) | `http://localhost:11434/v1` | `llama3.1:8b`, `qwen2.5:7b` |
| LM Studio (local) | `http://localhost:1234/v1` | the model loaded in LM Studio |
| vLLM, llama.cpp server (local) | `http://localhost:8000/v1` | the served model |
| OpenAI | empty | `gpt-4o-mini` |
| OpenRouter | `https://openrouter.ai/api/v1` | `meta-llama/llama-3.1-70b-instruct` |

**2. The two presets.**
- `CHAT_MODEL=nebula`: VU Nebula, the same OpenAI-style client with Nebula's address. Set `NEBULA_API_KEY` and `NEBULA_MODEL`; `python -m modules.chat_model.nebula` lists the models your key can use.
- `CHAT_MODEL=local_hf`: a Hugging Face model run on this machine by `transformers` (`CHAT_LOCAL_MODEL`, `CHAT_DEVICE`). Gated models such as Llama need a Hugging Face login; the chat says what to do.

**3. Anything else: one small class.** Copy `_stub.py` and implement `chat(messages) -> str`:
- `messages` is `[{"role": "system" | "user" | "assistant", "content": str}, …]`;
- on any failure, raise `ChatModelError("one readable sentence")`;
- optionally, `describe()` returns the model's name for the chat's header.

Then add the class to `REGISTRY["chat_model"]` in `config.py` (and a branch in `_build_chat_model` if it needs settings), and set `CHAT_MODEL` to its key.

## Errors

Nothing a model does can break the page. Every failure is shown in the chat as *"The assistant could not answer"* with one sentence and a *Try again* button:

| What happened | What the chat says |
|---|---|
| no key | No API key for Nebula. Set NEBULA_API_KEY in .env and restart the app. |
| key refused | … rejected the API key. Check CHAT_API_KEY in .env. |
| unknown model | … could not run the model 'x': (the service's reason) |
| too busy, over quota | … is busy or over its quota. Try again in a moment. |
| no answer in time | … did not answer within 90 s. Try again, or ask a shorter question. |
| not reachable | Could not reach … (its address). |
| server error | … answered with an error (HTTP 500). Try again in a moment. |
| an empty answer | … returned an empty answer. It stopped at the token limit (CHAT_MAX_TOKENS); a reasoning model may need more. |
| the app's server is down | Could not reach the app's server. Is it still running? |

The OpenAI-style client makes no retries, so a curator never waits for three timeouts in a row; *Try again* asks once more. Reasoning models' `<think>…</think>` is removed from the answer.

## What the model receives

Every question goes as three parts (`modules/curation_assistant.py`):
1. **The system prompt** (`SYSTEM_PROMPT`), which says:
   - the task: recommend where to look next, in at most four ideas: *Search* (keywords to type), *Term* (a thesaurus term to widen, narrow or shift the search) and *Perspective* (another angle, with the kind of object that carries it);
   - how the search tool works, so the suggestions can be typed as they are: keywords become Dutch thesaurus concepts, type AND place AND material; theme words are looked up as words only next to a place, and a theme also finds the objects that depict it;
   - to stay grounded: thesaurus terms from the list, ideas tied to the description or to kept objects, no invented objects or facts, Dutch keywords, respectful language about colonial contexts;
   - the format: plain text, one idea per line starting with its kind, under about 150 words, in the curator's language.
2. **The last few messages** of the chat (6), so follow-up questions work. A question that failed is left out.
3. **The context, then the question:**
   - the exhibition description;
   - the current search: its keywords and matched concepts;
   - the kept objects, one line each (`CHAT_CONTEXT_FIELDS`; at most 40, then a count);
   - the last 10 objects marked not relevant, titles only;
   - **thesaurus terms** near the search and the kept objects ([`concept_matching/neighbourhood.py`](../concept_matching/neighbourhood.py)): for each searched concept and each type, place and material the kept objects share, its broader term, a few narrower and related ones, and the themes whose labels match words of the description. They are real preferred labels, so a search built from them matches. The whole thesaurus (23,000 concepts) would not fit.

The page shows *Search:*, *Term:* and *Perspective:* in bold. Each exchange is logged as a `chat` event.
