import urllib.error

from SPARQLWrapper import JSON, POST, SPARQLWrapper

from modules.base import KnowledgeBase

# Queries longer than this go as POST: long VALUES lists (expanded concept
# hierarchies, batches of artifact URIs) would exceed the URL length limit of
# a GET request.
_POST_ABOVE_CHARS = 2000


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

    def __init__(self, endpoint_url: str, timeout: float = 60):
        self._endpoint_url = endpoint_url
        self._timeout = timeout

    def execute(self, sparql: str) -> list:
        # A new wrapper per call: execute() is called from several threads at once.
        wrapper = SPARQLWrapper(self._endpoint_url)
        wrapper.setQuery(sparql)
        wrapper.setReturnFormat(JSON)
        wrapper.setTimeout(self._timeout)
        if len(sparql) > _POST_ABOVE_CHARS:
            wrapper.setMethod(POST)
        try:
            results = wrapper.query().convert()
        except (TimeoutError, urllib.error.URLError) as exc:
            if isinstance(exc, TimeoutError) or isinstance(exc.reason, TimeoutError):
                raise TimeoutError(f"The collection's SPARQL endpoint did not answer within "
                                   f"{self._timeout:g} s. Try again, or use fewer keywords.") from exc
            raise
        bindings = results.get("results", {}).get("bindings", [])
        return [{var: row[var]["value"] for var in row} for row in bindings]
