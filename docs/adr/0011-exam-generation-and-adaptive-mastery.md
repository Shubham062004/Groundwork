# ADR 0011: Exam Generation Verification and Adaptive Mastery Model

## Status
Accepted

## Context
Generated MCQs can suffer from hallucinated facts, positional bias toward option A/B, weak distractors, or ambiguous wording unsupported by the source material. On the adaptive learning side, labeling a student "weak" in a topic after one or two questions causes noisy and discouraging recommendations.

## Decision
1. **Verified MCQ pipeline:** Allocate exam slots proportionally across selected topics (or inversely to topic mastery in practice mode), generate batches with structured JSON schemas (`MCQ_GENERATE_V1`), require a verbatim `supporting_quote` (`rapidfuzz.partial_ratio >= 90`) inside the cited chunks, deduplicate prompts (< 0.92 cosine similarity), run a blind LLM verifier without the answer key (`MCQ_VERIFY_V1`), retry failed slots up to 2 rounds, and shuffle option keys server-side with a seeded PRNG before saving.
2. **Deterministic grading and source snapshots:** Score attempts solely in Python against stored keys and preserve `supporting_quote` snapshots + page numbers on `question_sources` with `ON DELETE SET NULL`, keeping past exam results readable even after source PDFs are deleted.
3. **Weighted Beta-Bernoulli mastery:** Recompute `(alpha, beta, mastery)` per `(user, topic)` with 30-day exponential recency decay and asymmetric difficulty weights (missing easy questions weighs 1.25 vs 0.8 for hard; solving hard weighs 1.25 vs 0.8 for easy). Require at least 5 answered questions across at least 2 attempts before labeling `"Needs revision"`, `"Developing"`, or `"Strong"`, and generate up to 3 active recommendations using 70% weak-topic novel chunks and 30% mixed review.

## Consequences
- Every generated exam question carries a verifiable quote and passes an independent blind verification step before reaching a student.
- Difficulty/recency adjustments and sample-size thresholds keep mastery labels explainable, conservative, and free of premature diagnoses.
