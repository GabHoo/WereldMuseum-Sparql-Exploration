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
    """

    def __init__(self, endpoint_url: str):
        self._endpoint_url = endpoint_url

    def execute(self, sparql: str) -> list:
        # A new wrapper per call: execute() is called from several threads at once.
        wrapper = SPARQLWrapper(self._endpoint_url)
        wrapper.setQuery(sparql)
        wrapper.setReturnFormat(JSON)
        if len(sparql) > _POST_ABOVE_CHARS:
            wrapper.setMethod(POST)
        results = wrapper.query().convert()
        bindings = results.get("results", {}).get("bindings", [])
        return [{var: row[var]["value"] for var in row} for row in bindings]
