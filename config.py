"""
Central wiring: reads .env, resolves module keys to concrete classes,
and instantiates them with their module-specific constructor arguments
(DESIGN.md §19). .env.example documents every setting.

To add an implementation:
  1. Add an entry to REGISTRY[<type>] pointing to your class.
  2. If your class needs extra constructor args, add a branch in the
     corresponding _build_*() function and document the env var in .env.example.
  3. Set the env var in .env.
"""
import importlib
import os

from dotenv import load_dotenv

load_dotenv()

# ── Registry: key → dotted class path ────────────────────────────────────────

REGISTRY = {
    "query_generation": {
        "concept_query": "modules.query_generation.concept_query.ConceptQuery",
    },
    "concept_matcher": {
        "thesaurus": "modules.concept_matching.thesaurus_matcher.ThesaurusMatcher",
    },
    "knowledge_base": {
        "sparql_endpoint": "modules.knowledge_base.sparql_endpoint.SPARQLEndpoint",
        "rdf_file":        "modules.knowledge_base.rdf_file.RDFFile",
    },
    "selection": {
        "random":     "modules.selection.random_strategy.RandomStrategy",
        "clustering": "modules.selection.clustering_strategy.ClusteringStrategy",
        "rerank":     "modules.selection.rerank_strategy.RerankStrategy",
    },
    "alternative_queries": {
        "broader": "modules.alternative_queries.broader.BroaderAlternatives",
    },
    "text_query": {
        "words": "modules.text_query.words_in_records.WordsInRecords",
    },
    "theme_query": {
        "depicts": "modules.theme_query.depicted.DepictedThemes",
    },
    "exporter": {
        "json": "modules.exporter.json_exporter.JSONExporter",
    },
    "chat_model": {
        "openai_compatible": "modules.chat_model.openai_compatible.OpenAICompatibleChatModel",
        "nebula":            "modules.chat_model.nebula.NebulaChatModel",
        "local_hf":          "modules.chat_model.local_hf.LocalHFChatModel",
    },
    "exhibition_builder": {
        "digital_wall": "modules.exhibition_builder.digital_wall.DigitalWall",
    },
    "embedding": {
        "metadata_text": "modules.embedding.metadata_text.MetadataTextEncoder",
        "multimodal":    "modules.embedding.multimodal.MultimodalEncoder",
    },
}


def _load_class(module_type: str, key: str):
    """The class REGISTRY[module_type][key] names, imported only now."""
    dotted = REGISTRY[module_type][key]
    mod_path, class_name = dotted.rsplit(".", 1)
    return getattr(importlib.import_module(mod_path), class_name)


# ── General settings ──────────────────────────────────────────────────────────

N_PER_BATCH = int(os.getenv("N_PER_BATCH", "9"))   # cards per feed chunk

# Search funnel (DESIGN.md §4–5)
POOL_LIMIT        = int(os.getenv("POOL_LIMIT", "1000"))          # objects from the main query
WORKING_POOL_SIZE = int(os.getenv("WORKING_POOL_SIZE", "300"))    # N: objects sampled for the feed
DEFAULT_SURPRISE  = float(os.getenv("DEFAULT_SURPRISE", "0.25"))  # the slider's starting value
SAMPLING          = os.getenv("SAMPLING", "by_query").strip() or "by_query"   # by_query | pooled (modules/sampling.py)
SURPRISE_TAU      = float(os.getenv("SURPRISE_TAU", "1.0"))       # pooled: temperature at s = ½ (std. dev. of z)
SPARQL_TIMEOUT    = float(os.getenv("SPARQL_TIMEOUT", "60"))      # seconds without an answer per query

# The collection: what is specific to one graph (DESIGN.md §19.3)
ARTIFACT_FIELDS_FILE = os.getenv("ARTIFACT_FIELDS_FILE", "collections/wereld_museum/artifact_fields.json")
THESAURUS_FILES = [f.strip() for f in os.getenv("KEYWORD_MATCHING_THESAURUS_FILES", "").split(",") if f.strip()]


# ── Module builders ───────────────────────────────────────────────────────────

def _build_query_generation(key: str, hierarchy=None, matcher=None):
    cls = _load_class("query_generation", key)
    if key == "concept_query":
        matcher = matcher or _build_concept_matcher(os.getenv("CONCEPT_MATCHER", "thesaurus"))
        return cls(matcher=matcher, hierarchy=hierarchy, limit=POOL_LIMIT)
    return cls()


def _build_text_query(key: str, matcher, hierarchy, knowledge_base):
    cls = _load_class("text_query", key)
    if key == "words":
        fields = os.getenv("TEXT_QUERY_FIELDS", "").strip() or "title,description"
        return cls(
            matcher=matcher,
            hierarchy=hierarchy,
            knowledge_base=knowledge_base,
            fields_file=ARTIFACT_FIELDS_FILE,
            fields=tuple(f.strip() for f in fields.split(",") if f.strip()),
            limit=int(os.getenv("TEXT_QUERY_LIMIT", str(POOL_LIMIT))),
        )
    return cls()


def _build_theme_query(key: str, hierarchy, knowledge_base):
    cls = _load_class("theme_query", key)
    if key == "depicts":
        return cls(hierarchy=hierarchy, knowledge_base=knowledge_base,
                   limit=int(os.getenv("THEME_QUERY_LIMIT", str(POOL_LIMIT))))
    return cls()


def _build_alternative_queries(key: str, query_generation, hierarchy, knowledge_base):
    cls = _load_class("alternative_queries", key)
    if key == "broader":
        if not hasattr(query_generation, "query_for_expanded"):
            raise ValueError("ALTERNATIVE_QUERIES=broader needs QUERY_GENERATION=concept_query")
        return cls(
            query_generation=query_generation,
            hierarchy=hierarchy,
            knowledge_base=knowledge_base,
            limit=int(os.getenv("ALTERNATIVE_LIMIT", "500")),
            min_new=int(os.getenv("ALTERNATIVE_MIN_NEW", "50")),
            max_levels=int(os.getenv("ALTERNATIVE_MAX_LEVELS", "3")),
        )
    return cls()


def _build_relevance():
    """TextRelevance with RELEVANCE_MODEL (default: EMBEDDING_MODEL, the shared
    multilingual sentence-transformer), or None for RELEVANCE_MODEL=off."""
    from modules.embedding.sentence_model import DEFAULT_MODEL
    model = os.getenv("RELEVANCE_MODEL", "").strip() or os.getenv("EMBEDDING_MODEL", "").strip() or DEFAULT_MODEL
    if model.lower() == "off":
        return None
    from modules.relevance import DEFAULT_FIELDS, TextRelevance
    return TextRelevance(
        model_name=model,
        fields=os.getenv("RELEVANCE_TEXT_FIELDS", "").strip() or DEFAULT_FIELDS,
        length_prior=float(os.getenv("RELEVANCE_LENGTH_PRIOR", "25")),
    )


def _build_sessions():
    from modules.search_session import SessionStore
    return SessionStore(
        cache_dir=os.getenv("SESSION_DIR", ".cache/sessions").strip() or None,
        max_in_memory=int(os.getenv("SESSION_MEMORY", "20")),
        max_age_days=float(os.getenv("SESSION_MAX_AGE_DAYS", "7")),
    )


def _build_concept_matcher(key: str):
    cls = _load_class("concept_matcher", key)
    if key == "thesaurus":
        return cls(
            thesaurus_files=THESAURUS_FILES,
            sparql_endpoint_url=os.getenv("SPARQL_ENDPOINT_URL", ""),
            timeout=SPARQL_TIMEOUT,
        )
    return cls()


def _build_knowledge_base(key: str):
    cls = _load_class("knowledge_base", key)
    if key == "sparql_endpoint":
        return cls(endpoint_url=os.getenv("SPARQL_ENDPOINT_URL", ""), timeout=SPARQL_TIMEOUT)
    if key == "rdf_file":
        return cls(file_path=os.getenv("RDF_FILE_PATH", ""))
    return cls()


def rerank_kwargs() -> dict:
    """RerankStrategy settings from the RERANK_* env vars."""
    return {
        "scoring":     os.getenv("RERANK_SCORING", "rocchio").strip() or "rocchio",
        "beta":        float(os.getenv("RERANK_BETA", "1.0")),
        "gamma":       float(os.getenv("RERANK_GAMMA", "0.5")),
        "k":           int(os.getenv("RERANK_K", "3")),
        "prior_weight": float(os.getenv("RERANK_PRIOR_WEIGHT", "3")),
        "duplicate_threshold": float(os.getenv("RERANK_DUPLICATE_THRESHOLD", "0.97")),
        "wait":        float(os.getenv("RERANK_WAIT", "1.0")),
        "cross_query": os.getenv("RERANK_CROSS_QUERY", "true").strip().lower() != "false",
    }


def _build_selection(key: str, embedding=None, embedding_key: str = ""):
    # Embedding-based strategies get the EmbeddingService (None when EMBEDDING
    # is unset: they then select at random) and the view to work in.
    cls = _load_class("selection", key)
    if key == "clustering":
        from modules.selection.clustering import KMeansClusterer
        return cls(
            embedding=embedding,
            clusterer=KMeansClusterer(),
            view=embedding_view(embedding_key),
            n_clusters=int(os.getenv("CLUSTERING_N_CLUSTERS", str(2 * N_PER_BATCH))),
            steering_weight=float(os.getenv("CLUSTERING_STEERING_WEIGHT", "0.6")),
            shuffle_step=float(os.getenv("CLUSTERING_SHUFFLE_STEP", "0.25")),
            wait=float(os.getenv("CLUSTERING_WAIT", "3")),
        )
    if key == "rerank":
        return cls(embedding=embedding, view=embedding_view(embedding_key), **rerank_kwargs())
    return cls()


def _build_exporter(key: str):
    return _load_class("exporter", key)()


def _build_exhibition_builder(key: str):
    cls = _load_class("exhibition_builder", key)
    if key == "digital_wall":
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            image_model=os.getenv("DIGITAL_WALL_IMAGE_MODEL", "gpt-image-2"),
            image_size=os.getenv("DIGITAL_WALL_IMAGE_SIZE", "1024x1024"),
        )
    return cls()


def _build_logger():
    from modules.run_logger import RunLogger
    return RunLogger(
        log_file=os.getenv("LOG_FILE", "runs.log"),
        console=os.getenv("LOG_CONSOLE", "false").lower() == "true",
    )


def _build_artifact_fetcher(knowledge_base):
    from modules.artifact_fetcher import ArtifactFetcher
    return ArtifactFetcher(
        knowledge_base=knowledge_base,
        fields_file=ARTIFACT_FIELDS_FILE,
        workers=int(os.getenv("FETCH_WORKERS", "8")),
    )


def _build_image_cache():
    from modules.image_cache import ImageCache
    hosts = os.getenv("IMAGE_HOSTS", "collectie.wereldculturen.nl")
    return ImageCache(
        cache_dir=os.getenv("THUMBNAIL_CACHE_DIR", ".cache/thumbnails"),
        allowed_hosts=[h.strip() for h in hosts.split(",")],
        size=int(os.getenv("THUMBNAIL_SIZE", "480")),
        placeholder_file=os.getenv("PLACEHOLDER_IMAGE_FILE", "").strip(),
    )


def _build_chat_model(key: str):
    cls = _load_class("chat_model", key)
    if key == "local_hf":
        return cls(
            model_id=os.getenv("CHAT_LOCAL_MODEL", "meta-llama/Llama-3.2-1B-Instruct"),
            device=os.getenv("CHAT_DEVICE", "").strip() or None,   # default: mps → cuda → cpu
        )
    limits = {"timeout":    float(os.getenv("CHAT_TIMEOUT", "90")),
              "max_tokens": int(os.getenv("CHAT_MAX_TOKENS", "1024"))}
    if key == "openai_compatible":
        return cls(
            model=os.getenv("CHAT_MODEL_NAME", "").strip(),
            base_url=os.getenv("CHAT_BASE_URL", "").strip(),   # empty: OpenAI
            api_key=os.getenv("CHAT_API_KEY", "").strip(),
            **limits,
        )
    if key == "nebula":
        from modules.chat_model.nebula import NEBULA_BASE_URL
        return cls(
            api_key=os.getenv("NEBULA_API_KEY", ""),
            model=os.getenv("NEBULA_MODEL", "deepseek-r1:1.5b"),
            base_url=os.getenv("NEBULA_BASE_URL", NEBULA_BASE_URL),
            **limits,
        )
    return cls()


def _build_curation_assistant(chat_key: str):
    from modules.concept_matching.neighbourhood import ThesaurusNeighbourhood
    from modules.curation_assistant import DEFAULT_CONTEXT_FIELDS, CurationAssistant
    # The thesaurus terms the assistant may suggest: the matcher's own files.
    thesaurus = ThesaurusNeighbourhood.from_files(*THESAURUS_FILES) if THESAURUS_FILES else None
    return CurationAssistant(
        model=_build_chat_model(chat_key),
        context_fields=os.getenv("CHAT_CONTEXT_FIELDS", DEFAULT_CONTEXT_FIELDS),
        thesaurus=thesaurus or None,   # None also when no file could be read
    )


def embedding_view(key: str) -> str:
    """EMBEDDING_VIEW, or the embedding's own default (multimodal: fused, else text)."""
    return os.getenv("EMBEDDING_VIEW", "").strip() or ("fused" if key == "multimodal" else "text")


def _build_encoder(key: str):
    cls = _load_class("embedding", key)
    if key == "metadata_text":
        from modules.embedding.sentence_model import DEFAULT_MODEL
        from modules.relevance import DEFAULT_FIELDS   # the same text as the text score
        return cls(
            model_name=os.getenv("EMBEDDING_MODEL", DEFAULT_MODEL),
            fields=os.getenv("EMBEDDING_TEXT_FIELDS", "").strip() or DEFAULT_FIELDS,
        )
    if key == "multimodal":
        from modules.embedding.multimodal import DEFAULT_MODEL
        dim = os.getenv("EMBEDDING_DIM", "").strip()
        image_tokens = os.getenv("EMBEDDING_IMAGE_TOKENS", "").strip()
        return cls(
            model_name=os.getenv("EMBEDDING_MULTIMODAL_MODEL", DEFAULT_MODEL),
            views=(embedding_view(key),),
            dim=int(dim) if dim else None,
            device=os.getenv("EMBEDDING_DEVICE", "").strip() or None,
            dtype=os.getenv("EMBEDDING_DTYPE", "auto").strip() or "auto",
            batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "8")),
            image_tokens=int(image_tokens) if image_tokens else None,
        )
    return cls()


def build_embedding(key: str, image_cache=None):
    """EmbeddingService around the encoder for key. Imports happen here, so no
    embedding model is loaded unless EMBEDDING is set."""
    from modules.embedding.service import EmbeddingService
    return EmbeddingService(
        _build_encoder(key),
        image_cache or _build_image_cache(),
        batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "8")),
        cache_size=int(os.getenv("EMBEDDING_CACHE_SIZE", "5000")),
    )


def build_preloader(modules: dict, build_pool):
    """Preloader for the demo queries in PRELOAD_QUERIES, or None when unset."""
    path = os.getenv("PRELOAD_QUERIES", "").strip()
    if not path:
        return None
    import json
    import pathlib
    from modules.preload import Preloader
    queries = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return Preloader(queries, modules, modules["pool_cache"], build_pool,
                     max_objects=int(os.getenv("PRELOAD_MAX_OBJECTS", str(WORKING_POOL_SIZE))))


def build_modules() -> dict:
    """
    Build every module from .env; called once by app.py at startup.

    Always present: query_generation, knowledge_base, artifact_fetcher,
    image_cache, exporter, exhibition_builder, logger, selection, sessions.
    Only when configured: alternative_queries (ALTERNATIVE_QUERIES, default
    broader), text_query (TEXT_QUERY, default words), theme_query
    (THEME_QUERY, default depicts), relevance
    (RELEVANCE_MODEL, default on), pool_cache
    (PRELOAD_QUERIES), embedding (EMBEDDING), curation_assistant and
    chat_model_key (CHAT_MODEL). The RetrievalEvaluator is not built: it is
    run offline (python -m modules.retrieval_evaluator.diversity_evaluator).
    """
    qg_key  = os.getenv("QUERY_GENERATION", "concept_query")
    kb_key  = os.getenv("KNOWLEDGE_BASE", "sparql_endpoint")
    sel_key = os.getenv("SELECTION", "rerank").strip() or "rerank"
    from modules.sampling import METHODS
    if SAMPLING not in METHODS:
        raise ValueError(f"Unknown SAMPLING: {SAMPLING!r} ({' | '.join(METHODS)})")
    exp_key = os.getenv("EXPORTER", "json")
    eb_key  = os.getenv("EXHIBITION_BUILDER", "digital_wall")
    chat_key = os.getenv("CHAT_MODEL", "local_hf").strip()
    emb_key  = os.getenv("EMBEDDING", "").strip()
    alt_key  = os.getenv("ALTERNATIVE_QUERIES", "broader").strip()
    text_key = os.getenv("TEXT_QUERY", "words").strip()
    theme_key = os.getenv("THEME_QUERY", "depicts").strip()

    from modules.concept_hierarchy import ConceptHierarchy
    knowledge_base = _build_knowledge_base(kb_key)
    hierarchy = ConceptHierarchy(knowledge_base)
    matcher = _build_concept_matcher(os.getenv("CONCEPT_MATCHER", "thesaurus"))   # shared by q0 and the text query
    query_generation = _build_query_generation(qg_key, hierarchy, matcher)
    modules = {
        "query_generation":     query_generation,
        "knowledge_base":       knowledge_base,
        "artifact_fetcher":     _build_artifact_fetcher(knowledge_base),
        "image_cache":          _build_image_cache(),
        "exporter":             _build_exporter(exp_key),
        "exhibition_builder":   _build_exhibition_builder(eb_key),
        "logger":               _build_logger(),
        "sessions":             _build_sessions(),
    }
    if alt_key:
        modules["alternative_queries"] = _build_alternative_queries(alt_key, query_generation, hierarchy,
                                                                    knowledge_base)
    if text_key:
        modules["text_query"] = _build_text_query(text_key, matcher, hierarchy, knowledge_base)
    if theme_key:
        modules["theme_query"] = _build_theme_query(theme_key, hierarchy, knowledge_base)
    relevance = _build_relevance()
    if relevance:
        modules["relevance"] = relevance
    if os.getenv("PRELOAD_QUERIES", "").strip():
        from modules.preload import PoolCache
        modules["pool_cache"] = PoolCache(os.getenv("POOL_CACHE_DIR", ".cache/pools"))
    if emb_key:
        modules["embedding"] = build_embedding(emb_key, modules["image_cache"])
    # After the embedding: embedding-based strategies get it injected.
    modules["selection"] = _build_selection(sel_key, modules.get("embedding"), emb_key)
    if chat_key:
        modules["curation_assistant"] = _build_curation_assistant(chat_key)
        modules["chat_model_key"]     = chat_key
    return modules
