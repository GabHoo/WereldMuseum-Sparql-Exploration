from modules.alternative_queries.base import Source
from modules.theme_query.base import ThemeQuery


class MyThemeQuery(ThemeQuery):
    """
    Stub — copy this file, rename the class, implement generate(), then:
      1. Add an entry to REGISTRY["theme_query"] in config.py
         (and a branch in _build_theme_query if it needs arguments)
      2. Set THEME_QUERY=<your-key> in .env
    """

    def generate(self, concepts: list) -> Source | None:
        """
        concepts : the matched concepts, [{uri, label, feature}]
        Return Source(id=THEME, side=MAIN_SIDE, label=…, sparql=…, ids=[…])
        (THEME from modules/theme_query/base.py, MAIN_SIDE from
        modules/alternative_queries/base.py), or None when it does not
        apply. Never raise.
        """
        raise NotImplementedError
