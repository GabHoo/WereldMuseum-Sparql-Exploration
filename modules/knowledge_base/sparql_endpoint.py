import time
import urllib.error

from SPARQLWrapper import JSON, POST, SPARQLWrapper

from modules.base import KnowledgeBase

# Queries longer than this go as POST: long VALUES lists (expanded concept
# hierarchies, batches of artifact URIs) would exceed the URL length limit of
# a GET request.
_POST_ABOVE_CHARS = 2000

# A busy endpoint answers some of a search's parallel queries with HTTP 503
# (Service Temporarily Unavailable); one retry after a pause gets through.
# Timeouts (504, or no answer) are not retried: they would only double the wait.
_RETRY_ON = (503,)
_RETRY_AFTER = 1.5   # seconds


class SPARQLEndpoint(KnowledgeBase):
    """
    Executes SPARQL queries against a remote HTTP endpoint.

    Module-specific config (set via .env):
        SPARQL_ENDPOINT_URL : URL of the SPARQL endpoint
        SPARQL_TIMEOUT      : seconds without an answer before a query fails
                              (default 60). The Wereld Museum endpoint itself
                              gives up after about a minute (HTTP 504), so
                              waiting longer only helps when the network is
                              gone: without a timeout a query then hangs for
                              as long as the connection stays open (up to an
                              hour was seen after the laptop slept).
    """

    def __init__(self, endpoint_url: str, timeout: float = 60, retry_after: float = _RETRY_AFTER):
        self._endpoint_url = endpoint_url
        self._timeout = timeout
        self._retry_after = retry_after

    def execute(self, sparql: str) -> list:
        for attempt in (1, 2):
            try:
                results = self._query(sparql)
                break
            except urllib.error.HTTPError as exc:
                if attempt == 2 or exc.code not in _RETRY_ON:
                    raise
                time.sleep(self._retry_after)
        bindings = results.get("results", {}).get("bindings", [])
        return [{var: row[var]["value"] for var in row} for row in bindings]

    def _query(self, sparql: str) -> dict:
        # A new wrapper per call: execute() is called from several threads at once.
        wrapper = SPARQLWrapper(self._endpoint_url)
        wrapper.setQuery(sparql)
        wrapper.setReturnFormat(JSON)
        wrapper.setTimeout(self._timeout)
        if len(sparql) > _POST_ABOVE_CHARS:
            wrapper.setMethod(POST)
        try:
            return wrapper.query().convert()
        except urllib.error.HTTPError:
            raise   # an answer with an error status (503 is retried by execute)
        except (TimeoutError, urllib.error.URLError) as exc:
            if isinstance(exc, TimeoutError) or isinstance(exc.reason, TimeoutError):
                raise TimeoutError(f"The collection's SPARQL endpoint did not answer within "
                                   f"{self._timeout:g} s. Try again, or use fewer keywords.") from exc
            raise
