from modules.alternative_queries.base import Source
from modules.text_query.base import TextQuery


class MyTextQuery(TextQuery):
    """
    Stub — copy this file, rename the class, implement generate(), then:
      1. Add an entry to REGISTRY["text_query"] in config.py
         (and a branch in _build_text_query if it needs arguments)
      2. Set TEXT_QUERY=<your-key> in .env

    Ideas: words the chat assistant proposes from the description (and
    their Dutch translations), or other text fields such as intended use.
    """

    def generate(self, keywords: str, excluded=()) -> Source | None:
        """
        keywords : the curator's keywords, as typed
        excluded : concept URIs the curator removed from the search
        Return Source(id=TEXT, side=MAIN_SIDE, label=…, sparql=…, ids=[…])
        (TEXT from modules/text_query/base.py, MAIN_SIDE from
        modules/alternative_queries/base.py), or None when the query does
        not apply. Never raise.
        """
        raise NotImplementedError
