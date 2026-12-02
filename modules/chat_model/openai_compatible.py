"""
OpenAICompatibleChatModel — any chat service with an OpenAI-style API
(POST <base URL>/chat/completions). Most services have one: OpenAI itself,
VU Nebula (nebula.py builds on this class), local servers such as Ollama,
LM Studio, vLLM or llama.cpp, and routers such as OpenRouter. Plugging one
in is .env only:

    CHAT_MODEL=openai_compatible
    CHAT_BASE_URL=http://localhost:11434/v1   # e.g. Ollama; empty: OpenAI
    CHAT_API_KEY=                              # empty for a local server
    CHAT_MODEL_NAME=llama3.1:8b
    CHAT_TIMEOUT=90                            # seconds without an answer
    CHAT_MAX_TOKENS=1024

Every failure becomes a ChatModelError with one sentence the chat window can
show: no key, key rejected, unknown model, busy, no answer in time, not
reachable, an empty answer. Reasoning models' <think>…</think> is removed.
"""
import re
from urllib.parse import urlparse

import openai
from openai import OpenAI

from modules.base import ChatModel, ChatModelError

OPENAI_BASE_URL = "https://api.openai.com/v1"

# Reasoning models (e.g. deepseek-r1) put their thinking in <think>…</think>;
# only the answer after it is shown. An unclosed one (cut off by
# max_tokens) is removed to the end.
_THINK = re.compile(r"<think>.*?(</think>|$)", re.DOTALL)


class OpenAICompatibleChatModel(ChatModel):
    def __init__(self, model: str, base_url: str = "", api_key: str = "", timeout: float = 90,
                 max_tokens: int = 1024, service: str = "", key_env: str = "CHAT_API_KEY",
                 require_key: bool | None = None):
        """
        model       : the model name the service knows, e.g. "gpt-4o-mini", "llama3.1:8b"
        base_url    : the service's API root; empty for OpenAI
        api_key     : empty for local servers
        service     : how error messages name the service (default: its host)
        key_env     : the .env variable error messages point to
        require_key : refuse to start without a key (default: only for OpenAI itself)
        """
        self._model = model
        self._base_url = base_url or OPENAI_BASE_URL
        self._timeout = timeout
        self._max_tokens = max_tokens
        self._key_env = key_env
        self.service = service or f"The chat service at {urlparse(self._base_url).netloc or self._base_url}"
        if require_key is None:
            require_key = not base_url
        self._client = None
        if api_key or not require_key:
            # Local servers ignore the key, but the client insists on one. No
            # retries: the curator has a "Try again" button and should not
            # wait for three timeouts in a row.
            self._client = OpenAI(base_url=self._base_url, api_key=api_key or "none",
                                  timeout=timeout, max_retries=0)

    def describe(self) -> str:
        return self._model

    def chat(self, messages: list[dict]) -> str:
        if self._client is None:
            raise ChatModelError(f"No API key for {self.service}. Set {self._key_env} in .env and restart the app.")
        if not self._model:
            raise ChatModelError(f"No model name set for {self.service} (CHAT_MODEL_NAME in .env).")
        try:
            response = self._client.chat.completions.create(
                model=self._model, messages=messages, max_tokens=self._max_tokens)
        except (openai.AuthenticationError, openai.PermissionDeniedError) as e:
            raise ChatModelError(f"{self.service} rejected the API key. Check {self._key_env} in .env.") from e
        except (openai.NotFoundError, openai.BadRequestError) as e:
            raise ChatModelError(f"{self.service} could not run the model {self._model!r}: {e.message}") from e
        except openai.RateLimitError as e:
            raise ChatModelError(f"{self.service} is busy or over its quota. Try again in a moment.") from e
        except openai.APITimeoutError as e:   # before APIConnectionError, its parent
            raise ChatModelError(f"{self.service} did not answer within {self._timeout:g} s. "
                                 "Try again, or ask a shorter question.") from e
        except openai.APIConnectionError as e:
            raise ChatModelError(f"Could not reach {self.service} ({self._base_url}).") from e
        except openai.APIStatusError as e:
            raise ChatModelError(f"{self.service} answered with an error (HTTP {e.status_code}). "
                                 "Try again in a moment.") from e
        except openai.APIError as e:
            raise ChatModelError(f"{self.service} failed: {e}") from e

        choice = response.choices[0] if response.choices else None
        text = _THINK.sub("", (choice.message.content if choice else None) or "").strip()
        if not text:
            hint = (" It stopped at the token limit (CHAT_MAX_TOKENS); a reasoning model may need more."
                    if choice is not None and choice.finish_reason == "length" else "")
            raise ChatModelError(f"{self.service} returned an empty answer.{hint}")
        return text
