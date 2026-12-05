# ADR 001: RAGFlow-inspired retrieval pipeline instead of embedding the RAGFlow service

Date: 2026-10-26
Status: Accepted

## Context

The product brief asks WorkLoom to use [RAGFlow](https://github.com/infiniflow/ragflow) (Apache-2.0
licensed) as its knowledge processing and retrieval layer, with a backend adapter around RAGFlow's
supported APIs rather than a tight coupling to its internals.

RAGFlow ships as a full multi-service stack (its own API/task-executor containers, MySQL, Redis,
MinIO or another S3-compatible store, and Elasticsearch or Infinity as the document/vector store).
The project's own `docker/docker-compose.yml` and deployment docs recommend 16GB+ RAM for the
default profile, and its HTTP API is oriented around RAGFlow's own "dataset/knowledge base" and
chat-assistant objects rather than arbitrary per-passage permission filtering at query time.

WorkLoom's hard requirement (Section 6) is that **authorization must be enforced before retrieval**,
not filtered after the fact, and that revoking access must immediately stop old citations and shared
links from working. Doing that safely against an external retrieval service means either (a) giving
every department/visibility combination its own RAGFlow dataset and routing queries through the
right subset, or (b) building the chunking/embedding/retrieval path ourselves so the permission
check is a `WHERE` clause in the same query that does the vector search, not a second system to keep
in sync.

## Decision

WorkLoom implements its own ingestion → chunk → embed → retrieve → (optional) rerank pipeline in
the FastAPI backend, directly inspired by RAGFlow's documented approach:

- **Chunking**: layout-aware chunking for PDF/DOCX (paragraph/heading boundaries, not fixed
  character windows), falling back to recursive character splitting for TXT/Markdown/CSV — the same
  strategy RAGFlow documents for its "General" parser.
- **Embeddings**: pluggable embedding provider (Ollama local model by default; OpenAI/Gemini
  embeddings when configured), stored as `pgvector` columns on the chunk table so permission
  predicates and similarity search run in one SQL query.
- **Retrieval**: cosine similarity search filtered by the requesting user's accessible document IDs
  (computed from department/visibility ACL), optionally followed by a cross-encoder rerank step when
  a reranker is configured.
- **Citations**: every chunk keeps its source document id, version id, and character offsets, so a
  citation can always be resolved back to an exact passage in the source viewer.

RAGFlow itself is **not** deployed as a running service in this iteration. It remains the documented
reference for chunking/retrieval technique and is credited here and in the README. If a future stage
needs RAGFlow's more advanced parsers (e.g. its table-structure and knowledge-graph extraction) or
its hosted multi-tenant dataset management, it can be introduced behind the same
`RetrievalProvider` interface (`apps/api/app/services/retrieval/base.py`) without changing any
caller — at that point it would be deployed as an adapter target the way Section 3 describes,
pinned to a specific tagged release, with its license notice preserved.

## Consequences

- WorkLoom can be run and tested end-to-end on a single developer machine without a 16GB RAM
  service stack.
- Permission enforcement is a single source of truth (Postgres row-level filtering), verified by the
  same tests that verify retrieval.
- We do not inherit RAGFlow's table/graph extraction or its UI; "where the verified processing stack
  supports" PDF/DOCX table structure is therefore more limited than RAGFlow's own parsers until/unless
  a future ADR revisits this decision.
- Attribution: this project's retrieval design is inspired by RAGFlow (Apache License 2.0,
  https://github.com/infiniflow/ragflow). No RAGFlow source code is vendored into this repository.
