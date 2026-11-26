"""
CurationAssistant — answers the curator's chat messages about the current
selection, in short plain text (the chat window shows text as it is, so no
markdown).

Model-agnostic: the actual model is a ChatModel (modules/chat_model/), chosen
with CHAT_MODEL in .env; config.py builds the assistant around it.

Every message is sent together with the selection as compact text (one line
per item, from the Artifact fields in CHAT_CONTEXT_FIELDS) and the exhibition
theme, if the curator gave one. Stateless: earlier messages are not resent.
"""
from modules.base import ChatModel
from modules.selection.utils import metadata_linearization

DEFAULT_CONTEXT_FIELDS = "title,type,material,place,date,maker,intended_use"

SYSTEM_PROMPT = (
    "You are an assistant to a museum curator who is exploring a collection for an "
    "exhibition. You are given the objects the curator has kept so far, one per line, "
    "and possibly the curator's description of the exhibition.\n\n"
    "Answer the curator's question about these objects directly: what connects them "
    "(functions, materials, places, periods, makers, practices), what does not fit the "
    "description, or what kinds of objects or search words could be worth exploring "
    "next. Refer to single objects only as brief examples.\n\n"
    "Write plain text for a small chat window: at most about 120 words, short "
    "paragraphs, no markdown (no headings, bold, tables or bullet symbols). Answer in "
    "English."
)


class CurationAssistant:
    def __init__(self, model: ChatModel, context_fields: str = DEFAULT_CONTEXT_FIELDS):
        self._model = model
        self._linearize = metadata_linearization(context_fields)

    def reply(self, message: str, items: list, exhibition_theme: str = "") -> str:
        """
        message          : the curator's chat message
        items            : the selected pool items ({ id, title, properties })
        exhibition_theme : the curator's framing of the exhibition, may be empty
        Raises ChatModelError when the model cannot answer.
        """
        return self._model.chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": self._user_content(message, items, exhibition_theme)},
        ])

    def _user_content(self, message: str, items: list, exhibition_theme: str) -> str:
        parts = []
        if exhibition_theme:
            parts.append(f"Description of the exhibition: {exhibition_theme}")
        if items:
            lines = [f"{i}. {self._linearize(item) or item.get('title', 'Untitled')}"
                     for i, item in enumerate(items, 1)]
            parts.append(f"Selected objects ({len(items)}):\n" + "\n".join(lines))
        else:
            parts.append("No objects are selected yet.")
        parts.append(f"Curator: {message}")
        return "\n\n".join(parts)
