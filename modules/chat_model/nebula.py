"""
NebulaChatModel — the VU Nebula LLM service, which has an OpenAI-style API:
OpenAICompatibleChatModel with Nebula's address and key.

Follows networkinstitutevu/nebula-api-examples/nebula-text-prompt.py: the
official `openai` client pointed at Nebula's base URL with your Nebula key
(Nebula → Settings → Account → API Keys → Show).

Configure via .env:
    CHAT_MODEL=nebula
    NEBULA_API_KEY=...
    NEBULA_MODEL=deepseek-r1:1.5b
    NEBULA_BASE_URL=https://nebula.cs.vu.nl/api/   (optional)
    CHAT_TIMEOUT=90, CHAT_MAX_TOKENS=1024           (optional)

List the models your key can use:
    python -m modules.chat_model.nebula
"""
from modules.base import ChatModelError
from modules.chat_model.openai_compatible import OpenAICompatibleChatModel

NEBULA_BASE_URL = "https://nebula.cs.vu.nl/api/"


class NebulaChatModel(OpenAICompatibleChatModel):
    def __init__(self, api_key: str, model: str = "deepseek-r1:1.5b", base_url: str = NEBULA_BASE_URL,
                 max_tokens: int = 1024, timeout: float = 90):
        super().__init__(model=model, base_url=base_url, api_key=api_key, timeout=timeout,
                         max_tokens=max_tokens, service="Nebula", key_env="NEBULA_API_KEY",
                         require_key=True)

    def list_models(self) -> list[str]:
        if self._client is None:
            raise ChatModelError("No API key for Nebula. Set NEBULA_API_KEY in .env and restart the app.")
        return [m.id for m in self._client.models.list().data]


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.getcwd(), ".env"))
    model = NebulaChatModel(api_key=os.getenv("NEBULA_API_KEY", ""),
                            base_url=os.getenv("NEBULA_BASE_URL", NEBULA_BASE_URL))
    try:
        print("Nebula models:", ", ".join(model.list_models()))
    except Exception as e:
        print("Could not list Nebula models:", e)
