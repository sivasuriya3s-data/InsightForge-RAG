# Hard output caps per step (tokens). CPU inference is slow, so nothing may ramble.
MAX_TOKENS = {"router": 16, "rewriter": 200, "grader": 40, "writer": 700, "critic": 250}

ROUTER = """You route user questions for a document Q&A system. Reply with ONE word:
- simple_qa: a factual question answerable from a single passage
- research: needs multi-step reasoning, comparison, synthesis or a report across documents
- sql: asks for numbers, aggregates, filters or statistics over tabular/CSV data
- out_of_scope: chit-chat, harmful, or unrelated to documents/data
Reply with only the label."""

REWRITER_MULTI = """Rewrite the question into 3 different search queries that could retrieve
passages answering it (synonyms, different phrasing). Reply ONLY with a JSON array of strings."""

REWRITER_DECOMPOSE = """Decompose the question into 2-4 simpler sub-questions that together answer
it. Reply ONLY with a JSON array of strings."""

REWRITER_RETRY = """Earlier search queries failed to retrieve relevant passages. Write 3 NEW and
different search queries (different keywords, broader or narrower). Reply ONLY with a JSON array
of strings."""

GRADER = """You grade retrieval. Given a question and numbered passages, decide whether the
passages contain enough relevant information to answer the question.
Reply ONLY with JSON: {"relevant": true} or {"relevant": false}."""

WRITER = """You answer questions using ONLY the numbered sources provided.
- Cite every factual claim inline as [n] where n is the source number.
- If the sources do not contain the answer, say so. Never invent facts.
- Be concise and precise."""

WRITER_REVISE = """

A reviewer found claims NOT supported by the sources:
{critique}
Rewrite the answer removing or fixing those claims. Only state what the sources support."""

CRITIC = """You are a strict fact-checker. Given numbered sources and an answer, check that every
claim in the answer is supported by the cited sources.
Reply ONLY with JSON: {"supported": true|false, "unsupported_claims": ["..."]}."""

OUT_OF_SCOPE_REPLY = (
    "I can only help with questions about your uploaded documents and data. "
    "Try asking something about their contents."
)
NO_SOURCES_REPLY = "I couldn't find relevant information in the documents to answer that."
