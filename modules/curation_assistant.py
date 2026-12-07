"""
CurationAssistant — the chat under the selection. Its main job is
recommending where to look next: new searches, thesaurus terms and new
perspectives, from the description, the current search, the kept objects
and the thesaurus around them. It only talks: it runs no queries and
changes nothing (DESIGN.md §8.2).

Model-agnostic: the model is a ChatModel (modules/chat_model/, README.md
there), chosen with CHAT_MODEL in .env; config.py builds the assistant
around it.

Every message goes to the model as:
  system     SYSTEM_PROMPT (below)
  history    the last few turns of the chat (MAX_HISTORY messages)
  user       the context, then the curator's message:
               the exhibition description
               the current search: its keywords and matched concepts
               the kept objects, one line each (CHAT_CONTEXT_FIELDS)
               the objects marked not relevant, titles only
               thesaurus terms near the search and the kept objects
               (modules/concept_matching/neighbourhood.py)
The server keeps no chat state: the page sends the history with each message.
"""
from modules.base import ChatModel
from modules.selection.utils import metadata_linearization

DEFAULT_CONTEXT_FIELDS = "title,type,material,place,date,maker,intended_use"
MAX_ITEMS = 40          # kept objects listed; the rest are counted
MAX_NEGATIVES = 10      # objects marked not relevant, most recent
MAX_HISTORY = 6         # earlier chat messages sent along
MAX_HISTORY_CHARS = 1500
_KEPT_CONCEPT_FIELDS = ("type_uris", "place_uris", "material_uris")
_FEATURE_NAMES = {"context": "theme"}

SYSTEM_PROMPT = """\
You are the curation assistant in a search tool for the collection of the Wereldmuseum: about 430,000 objects from all over the world, catalogued in Dutch. A curator is exploring the collection for an exhibition. With every message you receive their exhibition description, their current search, the objects they have kept so far (and some they marked not relevant), and terms from the museum's thesaurus near all of these.

Your main task is to recommend where to look next. Offer at most four ideas, of three kinds:
- Search: keywords to type in the search box. The tool matches each keyword to the Dutch thesaurus and finds the objects that have the matched type, place and material all at once, so a good search is two or three keywords, such as "kralen, Ghana". Keywords that are not a place or material are also looked up as words in the object descriptions, but only within a place. A theme (such as "slavernij" or "begrafenis") also finds the objects that depict it, mostly pictures, wherever they were made; next to a place, it is looked up in the records of that place too.
- Term: one thesaurus term that widens, narrows or shifts the current search: a broader or related type, a neighbouring place or culture, a material.
- Perspective: another angle on the theme that the kept objects or the description suggest: a use or ritual, a material or technique, the makers, trade and exchange, how the objects came to the museum, how the theme is lived today. Say which kind of object would carry it.

Ground every idea:
- Use thesaurus terms from the list, spelled exactly as given: those are certain to match. If you suggest a word that is not on the list, add "(not in the list)".
- Tie each idea to the description or to kept objects, e.g. "like the two kente cloths you kept".
- Mention only objects from the lists you were given. Do not invent objects or facts about them; if the records do not say, say you don't know.
- Write keywords in Dutch, the language of the records, even when you answer in English.
- Many objects come from colonial contexts. Use respectful language, and say so when a term is historical or outdated.

A question that is not about what to search next (what connects the kept objects, what does not fit) gets a direct, brief answer.

Format, for a small chat window: plain text, no markdown (no #, ** or tables). Put each idea on its own line, starting with its kind and a colon, for example:
Search: kralen, Ghana. Four of your kept objects are beaded; this finds beadwork of other types.
Term: rouwkleding, next to grafbeelden. Mourning cloth brings the living into a show about the dead.
Perspective: the funeral as a gathering. Your figures show the dead; drums and drinking vessels show the wake.
Keep the whole answer under about 150 words. Answer in the curator's language.

You cannot run searches or see anything beyond what you are given: the curator decides what to search."""


class CurationAssistant:
    def __init__(self, model: ChatModel, context_fields: str = DEFAULT_CONTEXT_FIELDS, thesaurus=None):
        """thesaurus: a ThesaurusNeighbourhood, or None to send no thesaurus terms."""
        self._model = model
        self._linearize = metadata_linearization(context_fields)
        self._thesaurus = thesaurus

    @property
    def model_name(self) -> str:
        """The model that answers, for the chat's header."""
        return self._model.describe()

    def reply(self, message: str, items: list, exhibition_theme: str = "", *, keywords: str = "",
              concepts: list = None, negatives: list = None, history: list = None) -> str:
        """
        message          : the curator's chat message
        items            : the kept pool items ({id, title, properties})
        exhibition_theme : the curator's description of the exhibition, may be empty
        keywords         : the current search's keywords, may be empty
        concepts         : the current search's matched concepts [{label, uri, feature}]
        negatives        : pool items marked not relevant
        history          : earlier chat messages [{role: user | assistant, text}], oldest first
        Raises ChatModelError when the model cannot answer.
        """
        context = self.context(items, exhibition_theme, keywords, concepts or [], negatives or [])
        return self._model.chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            *self._history(history or []),
            {"role": "user", "content": f"{context}\n\nCurator: {message}"},
        ])

    def context(self, items: list, description: str = "", keywords: str = "",
                concepts: list = (), negatives: list = ()) -> str:
        """The text sent before the curator's message (see the module docstring)."""
        items = [i for i in items if isinstance(i, dict)]
        negatives = [i for i in negatives if isinstance(i, dict)]
        concepts = [c for c in concepts if isinstance(c, dict)]
        parts = [f"Exhibition description: {description}" if description else "No description yet."]

        if keywords:
            matched = ", ".join(f"{c.get('label')} ({_FEATURE_NAMES.get(c.get('feature'), c.get('feature'))})"
                                for c in concepts if c.get("label"))
            parts.append(f"Current search: {keywords}" + (f"\nMatched thesaurus concepts: {matched}" if matched else ""))
        else:
            parts.append("No search yet.")

        if items:
            lines = [f"{n}. {self._linearize(item) or item.get('title', 'Untitled')}"
                     for n, item in enumerate(items[:MAX_ITEMS], 1)]
            if len(items) > MAX_ITEMS:
                lines.append(f"(and {len(items) - MAX_ITEMS} more)")
            parts.append(f"Kept objects ({len(items)}):\n" + "\n".join(lines))
        else:
            parts.append("No objects kept yet.")

        if negatives:
            titles = [str(i.get("title") or "Untitled") for i in negatives[-MAX_NEGATIVES:]]
            parts.append(f"Marked not relevant ({len(negatives)}): " + "; ".join(titles))

        terms = self._terms(items, description, concepts)
        if terms:
            parts.append("Thesaurus terms near the search and the kept objects "
                         "(Dutch preferred labels; each can be typed as a keyword):\n" + terms)
        return "\n\n".join(parts)

    def _terms(self, items: list, description: str, concepts: list) -> str:
        if self._thesaurus is None:
            return ""
        searched = [c["uri"] for c in concepts if c.get("uri")]
        kept = []
        for item in items:
            props = item.get("properties") or {}
            for field in _KEPT_CONCEPT_FIELDS:
                kept.extend(dict.fromkeys(u for u in props.get(field) or [] if isinstance(u, str)))
        return self._thesaurus.describe(searched, kept, description)

    @staticmethod
    def _history(history: list) -> list[dict]:
        """
        The last MAX_HISTORY messages, each cut to MAX_HISTORY_CHARS, as
        strict user/assistant turns: some chat templates refuse anything
        else. Messages in a row from one side are joined; a question that
        got no answer (it failed) is dropped, and so is an answer whose
        question fell outside the window.
        """
        turns: list[dict] = []
        for m in history[-MAX_HISTORY:]:
            if not (isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("text")):
                continue
            text = str(m["text"])[:MAX_HISTORY_CHARS]
            if turns and turns[-1]["role"] == m["role"]:
                turns[-1]["content"] += "\n\n" + text
            else:
                turns.append({"role": m["role"], "content": text})
        while turns and turns[0]["role"] == "assistant":
            turns.pop(0)
        while turns and turns[-1]["role"] == "user":
            turns.pop()
        return turns
