"""ORM models package.

Import all ORM model modules here so Base.metadata registers every table for Alembic.
"""

from app.db.base import Base
from app.models.attempt_answer import AttemptAnswer
from app.models.audit_event import AuditEvent
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.llm_call import LLMCall
from app.models.password_reset_token import PasswordResetToken
from app.models.processing_job import ProcessingJob
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.recommendation import Recommendation
from app.models.session import Session
from app.models.topic import Topic
from app.models.topic_mastery import TopicMastery
from app.models.user import User

__all__ = [
    "AttemptAnswer",
    "AuditEvent",
    "Base",
    "ChatMessage",
    "ChatSession",
    "Chunk",
    "Document",
    "DocumentPage",
    "Exam",
    "ExamAttempt",
    "LLMCall",
    "PasswordResetToken",
    "ProcessingJob",
    "Question",
    "QuestionSource",
    "Recommendation",
    "Session",
    "Topic",
    "TopicMastery",
    "User",
]
