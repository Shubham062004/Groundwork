# ADR 0010: Hybrid Retrieval with Reciprocal Rank Fusion and Evidence Threshold

## Status
Accepted

## Context
Pure semantic vector search occasionally misses exact technical terms, formulas, acronyms, and proper nouns in study materials, while pure keyword search misses paraphrased conceptual questions. Passing weak matches to an LLM encourages hallucination.

## Decision
Execute pgvector cosine top-20 and PostgreSQL `websearch_to_tsquery` full-text top-20 concurrently over ready documents owned by `user_id`, drop vector hits below `RETRIEVAL_MIN_SIMILARITY` (default 0.35), and merge surviving candidates using Reciprocal Rank Fusion (`k=60`, top 6). If no chunks pass, return `insufficient_evidence` without invoking the answer LLM.

## Consequences
- Grounded answers benefit from both conceptual recall and exact-term precision.
- Queries outside the uploaded documents short-circuit cleanly with an honest insufficient-evidence state rather than speculative LLM replies.
- Ownership filtering (`user_id`) is enforced inside every retrieval query.
