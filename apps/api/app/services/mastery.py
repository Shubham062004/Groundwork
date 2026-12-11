from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.attempt_answer import AttemptAnswer
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.question import Question
from app.models.topic import Topic
from app.models.topic_mastery import TopicMastery

_CORRECT_WEIGHTS = {"easy": 0.8, "medium": 1.0, "hard": 1.25}
_INCORRECT_WEIGHTS = {"easy": 1.25, "medium": 1.0, "hard": 0.8}


@dataclass(frozen=True)
class TopicObservation:
    attempt_id: uuid.UUID
    practiced_at: datetime
    is_correct: bool
    difficulty: str


def _compute_alpha_beta_mastery(
    observations: list[TopicObservation],
    *,
    now: datetime,
) -> tuple[float, float, float]:
    alpha = 1.0
    beta = 1.0
    for obs in observations:
        age_days = max(0.0, (now - obs.practiced_at).total_seconds() / 86_400.0)
        recency_weight = 0.5 ** (age_days / 30.0)
        if obs.is_correct:
            diff_weight = _CORRECT_WEIGHTS.get(obs.difficulty, 1.0)
            alpha += diff_weight * recency_weight
        else:
            diff_weight = _INCORRECT_WEIGHTS.get(obs.difficulty, 1.0)
            beta += diff_weight * recency_weight
    mastery = alpha / (alpha + beta)
    return round(alpha, 4), round(beta, 4), round(mastery, 4)


def classify_mastery_label(
    *,
    mastery: float,
    n_questions: int,
    n_attempts: int,
) -> str:
    """Assign explainable mastery label; never label a topic weak without sufficient evidence."""
    if n_questions < 5 or n_attempts <= 1:
        return "not_enough_data"
    if mastery < 0.55:
        return "needs_revision"
    if mastery < 0.75:
        return "developing"
    return "strong"


async def recompute_user_topic_mastery(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[TopicMastery]:
    """Recompute weighted Beta-Bernoulli mastery for all topics of a user from finalized attempts."""
    now = datetime.now(UTC)

    topics_res = await session.execute(select(Topic).where(Topic.user_id == user_id))
    user_topics = list(topics_res.scalars().all())
    valid_topic_ids = {t.id for t in user_topics}

    attempts_res = await session.execute(
        select(ExamAttempt)
        .where(
            ExamAttempt.user_id == user_id,
            ExamAttempt.status.in_(["submitted", "expired"]),
        )
        .options(
            selectinload(ExamAttempt.answers),
            selectinload(ExamAttempt.exam).selectinload(Exam.questions),
        )
        .order_by(ExamAttempt.submitted_at.asc(), ExamAttempt.created_at.asc())
    )
    attempts = list(attempts_res.scalars().all())

    by_topic: dict[uuid.UUID, list[TopicObservation]] = {}
    for attempt in attempts:
        practiced_at = attempt.submitted_at or attempt.started_at
        answers_by_qid: dict[uuid.UUID, AttemptAnswer] = {
            ans.question_id: ans for ans in attempt.answers
        }
        for q in attempt.exam.questions:
            if q.status != "active" or q.topic_id is None or q.topic_id not in valid_topic_ids:
                continue
            ans = answers_by_qid.get(q.id)
            is_correct = bool(ans.is_correct) if ans and ans.is_correct is not None else False
            by_topic.setdefault(q.topic_id, []).append(
                TopicObservation(
                    attempt_id=attempt.id,
                    practiced_at=practiced_at,
                    is_correct=is_correct,
                    difficulty=q.difficulty,
                )
            )

    await session.execute(delete(TopicMastery).where(TopicMastery.user_id == user_id))

    rows: list[TopicMastery] = []
    for topic in user_topics:
        obs_list = by_topic.get(topic.id, [])
        if not obs_list:
            continue

        distinct_attempts = list(dict.fromkeys(obs.attempt_id for obs in obs_list))
        n_questions = len(obs_list)
        n_attempts = len(distinct_attempts)
        alpha, beta, mastery = _compute_alpha_beta_mastery(obs_list, now=now)
        label = classify_mastery_label(
            mastery=mastery,
            n_questions=n_questions,
            n_attempts=n_attempts,
        )

        trend_direction = "flat"
        trend_delta = 0.0
        if n_attempts >= 2:
            latest_attempt_id = distinct_attempts[-1]
            prior_obs = [obs for obs in obs_list if obs.attempt_id != latest_attempt_id]
            if prior_obs:
                _, _, prior_mastery = _compute_alpha_beta_mastery(prior_obs, now=now)
                delta = round(mastery - prior_mastery, 4)
                trend_delta = delta
                if delta > 0.015:
                    trend_direction = "up"
                elif delta < -0.015:
                    trend_direction = "down"

        last_practiced_at = max(obs.practiced_at for obs in obs_list)
        rows.append(
            TopicMastery(
                user_id=user_id,
                topic_id=topic.id,
                alpha=alpha,
                beta=beta,
                n_questions=n_questions,
                n_attempts=n_attempts,
                mastery=mastery,
                label=label,
                trend_direction=trend_direction,
                trend_delta=trend_delta,
                last_practiced_at=last_practiced_at,
            )
        )

    session.add_all(rows)
    await session.flush()
    return rows
