"""
RunLogger — records every curation event to a JSON Lines file and/or stdout.

Each call to log_*() appends one JSON object on its own line so the log is
machine-readable (one json.loads() per line) and never needs to be fully
loaded into memory.

Controlled by two env vars (set in .env, documented in .env.example):
    LOG_FILE     path to the log file  (default: runs.log)
    LOG_CONSOLE  "true" to also print each record to stdout  (default: false)
"""
import json
from datetime import datetime, timezone


class RunLogger:
    def __init__(self, log_file: str = "runs.log", console: bool = False):
        self._path    = log_file
        self._console = console

    # ── public API ────────────────────────────────────────────────────────────

    def log_search(self, query: str, sparql: str, pool: list, displayed: list, query_features: dict = None,
                   exhibition_theme: str = "", selection_debug: dict = None, **extra) -> None:
        """`pool` is the working pool; extra fields (search_id, surprise,
        sources, n_candidates, timings, …) are added to the record as given."""
        self._emit({
            "event":            "search",
            "query":            query,
            "exhibition_theme": exhibition_theme,
            "query_features":   query_features or {},
            "sparql":           sparql,
            "pool_size":        len(pool),
            "displayed_ids":    [i["id"] for i in displayed],
            "pool":             pool,
            "displayed":        displayed,
            "selection_debug":  selection_debug,
            **extra,
        })

    def log_next(self, history: dict, displayed: list, selection_debug: dict = None, **extra) -> None:
        self._emit({
            "event":         "next",
            "history":       history,
            "displayed_ids": [i["id"] for i in displayed],
            "displayed":     displayed,
            "selection_debug": selection_debug,
            **extra,
        })

    def log_concepts(self, removed: list, hidden: int, **extra) -> None:
        """The curator removed a concept chip or put one back: the concepts
        removed now and how many objects that hides."""
        self._emit({"event": "concepts", "removed": removed, "hidden": hidden, **extra})

    def log_export(self, items: list, meta: dict) -> None:
        self._emit({
            "event":       "export",
            "meta":        meta,
            "items_count": len(items),
            "items":       items,
        })

    def log_chat(self, message: str, reply: str, items: list, exhibition_theme: str = "", **extra) -> None:
        """extra fields (e.g. keywords) are added to the record as given."""
        self._emit({
            "event":            "chat",
            "message":          message,
            "exhibition_theme": exhibition_theme,
            "item_ids":         [i.get("id") for i in items if isinstance(i, dict)],
            "reply":            reply,
            **extra,
        })

    # ── internal ──────────────────────────────────────────────────────────────

    def _emit(self, record: dict) -> None:
        record["timestamp"] = datetime.now(timezone.utc).isoformat()
        line = json.dumps(record, ensure_ascii=False, default=str)
        if self._path:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self._console:
            print(line, flush=True)
