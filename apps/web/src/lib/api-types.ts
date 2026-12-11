export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface DependencyCheck {
  status: "ok" | "degraded" | "error";
  latency_ms?: number | null;
  detail?: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "error";
  service: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyCheck>;
}

export interface UserResponse {
  id: string;
  name: string;
  email: string;
  role: string;
  status: string;
  email_verified_at: string | null;
  created_at: string;
}

export interface AuthResponse {
  user: UserResponse;
}

export interface MessageResponse {
  message: string;
}

export interface SessionInfoResponse {
  id: string;
  user_agent: string | null;
  last_seen_at: string;
  expires_at: string;
  created_at: string;
  is_current: boolean;
}

export interface ProcessingJobResponse {
  id: string;
  document_id: string;
  kind: string;
  status: string;
  stage: string;
  progress: number;
  attempts: number;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  metrics_json: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface ChatCitation {
  source_label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number;
  page_end: number;
  excerpt: string;
  extraction_method: string;
}

export interface ChatMessageResponse {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  status: "streaming" | "completed" | "insufficient_evidence" | "error";
  model: string | null;
  citations_json: ChatCitation[] | null;
  retrieval_json: Record<string, unknown> | null;
  prompt_version: string | null;
  created_at: string;
}

export interface ChatSessionResponse {
  id: string;
  title: string;
  document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface ChatSessionListResponse {
  items: ChatSessionResponse[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ChatSessionDetailResponse extends ChatSessionResponse {
  messages: ChatMessageResponse[];
  suggested_questions: string[];
}

export interface DifficultyMix {
  easy: number;
  medium: number;
  hard: number;
}

export interface QuestionOption {
  key: string;
  text: string;
}

export interface QuestionSourceResponse {
  id: string;
  document_id: string | null;
  chunk_id: string | null;
  document_title: string;
  document_available: boolean;
  page_start: number;
  page_end: number;
  supporting_quote: string;
}

export interface ExamQuestionPublicResponse {
  id: string;
  exam_id: string;
  position: number;
  type: string;
  prompt: string;
  options: QuestionOption[];
  difficulty: "easy" | "medium" | "hard";
  topic_id: string | null;
  topic_name: string | null;
  marks: number;
  status: string;
  verifier_passed: boolean;
  sources: QuestionSourceResponse[];
}

export interface ExamGenerationReport {
  stage?: string;
  progress?: number;
  requested?: number;
  accepted?: number;
  completed_slots?: number;
  total_slots?: number;
  rounds_run?: number;
  rejected_by_reason?: Record<string, number>;
  error?: string;
}

export interface ExamResponse {
  id: string;
  title: string;
  mode: "standard" | "practice";
  settings_json: {
    document_ids?: string[];
    topic_ids?: string[];
    question_count?: number;
    difficulty_mix?: DifficultyMix;
    duration_minutes?: number | null;
    marks_per_question?: number;
    negative_marking?: boolean;
    recommendation_id?: string | null;
  };
  status: "generating" | "draft" | "published" | "failed";
  generation_report_json: ExamGenerationReport | null;
  version: number;
  published_at: string | null;
  question_count: number;
  created_at: string;
  updated_at: string;
}

export interface ExamDetailResponse extends ExamResponse {
  questions: ExamQuestionPublicResponse[];
}

export interface ExamStatusResponse {
  id: string;
  status: "generating" | "draft" | "published" | "failed";
  version: number;
  generation_report_json: ExamGenerationReport | null;
  question_count: number;
}

export interface ExamListResponse {
  items: ExamResponse[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface AttemptAnswerStateResponse {
  question_id: string;
  selected_key: string | null;
  flagged: boolean;
  time_spent_ms: number;
  answered_at: string | null;
}

export interface AttemptDetailResponse {
  id: string;
  exam_id: string;
  exam_title: string;
  exam_mode: string;
  status: "in_progress" | "submitted" | "expired";
  started_at: string;
  deadline_at: string | null;
  submitted_at: string | null;
  server_now: string;
  remaining_seconds: number | null;
  score: number | null;
  max_score: number;
  questions: ExamQuestionPublicResponse[];
  answers: AttemptAnswerStateResponse[];
}

export interface AttemptSummaryResponse {
  id: string;
  exam_id: string;
  status: "in_progress" | "submitted" | "expired";
  started_at: string;
  deadline_at: string | null;
  submitted_at: string | null;
  score: number | null;
  max_score: number;
}

export interface AttemptQuestionResultResponse {
  id: string;
  position: number;
  prompt: string;
  options: QuestionOption[];
  difficulty: string;
  topic_id: string | null;
  topic_name: string | null;
  marks: number;
  selected_key: string | null;
  correct_key: string;
  is_correct: boolean;
  marks_awarded: number;
  flagged: boolean;
  time_spent_ms: number;
  explanation: string;
  sources: QuestionSourceResponse[];
}

export interface TopicBreakdownItem {
  topic_id: string | null;
  topic_name: string;
  total_questions: number;
  correct_count: number;
  accuracy: number;
  score: number;
  max_score: number;
}

export interface PreviousAttemptComparison {
  previous_attempt_id: string;
  previous_score: number;
  previous_max_score: number;
  previous_percentage: number;
  percentage_delta: number;
  submitted_at: string;
}

export interface AttemptResultResponse {
  id: string;
  exam_id: string;
  exam_title: string;
  exam_mode: string;
  status: string;
  started_at: string;
  submitted_at: string;
  time_taken_seconds: number;
  score: number;
  max_score: number;
  percentage: number;
  correct_count: number;
  incorrect_count: number;
  unanswered_count: number;
  total_questions: number;
  scoring_note: string;
  questions: AttemptQuestionResultResponse[];
  topic_breakdown: TopicBreakdownItem[];
  previous_attempt: PreviousAttemptComparison | null;
}

export interface NextStepAction {
  kind: string;
  title: string;
  description: string;
  cta_label: string;
  href: string;
  recommendation_id: string | null;
}

export interface AttemptTrendPoint {
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  percentage: number;
  score: number;
  max_score: number;
  submitted_at: string;
}

export interface RecentDocumentItem {
  id: string;
  title: string;
  status: "uploaded" | "processing" | "ready" | "failed";
  page_count: number;
  created_at: string;
}

export interface RecentExamItem {
  id: string;
  title: string;
  status: "generating" | "draft" | "published" | "failed";
  mode: "standard" | "practice";
  question_count: number;
  created_at: string;
}

export interface RecentChatItem {
  id: string;
  title: string;
  updated_at: string;
}

export interface ProgressOverviewResponse {
  total_documents: number;
  ready_documents: number;
  total_exams: number;
  completed_attempts: number;
  average_percentage: number | null;
  topics_strong: number;
  topics_developing: number;
  topics_needs_revision: number;
  topics_not_enough_data: number;
  next_step: NextStepAction;
  in_progress_attempt_id: string | null;
  in_progress_exam_title: string | null;
  score_trend: AttemptTrendPoint[];
  recent_documents: RecentDocumentItem[];
  recent_exams: RecentExamItem[];
  recent_chats: RecentChatItem[];
}

export interface TopicMasteryItemResponse {
  topic_id: string;
  topic_name: string;
  document_id: string;
  document_title: string;
  alpha: number;
  beta: number;
  n_questions: number;
  n_attempts: number;
  accuracy: number | null;
  mastery: number;
  label: "not_enough_data" | "needs_revision" | "developing" | "strong";
  trend_direction: "up" | "down" | "flat";
  trend_delta: number;
  last_practiced_at: string | null;
}

export interface TopicMistakeResponse {
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  question_id: string;
  prompt: string;
  selected_key: string | null;
  correct_key: string;
  explanation: string;
  submitted_at: string;
  sources: QuestionSourceResponse[];
}

export interface TopicPassagePreview {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number;
  page_end: number;
  excerpt: string;
  extraction_method: string;
}

export interface TopicMasteryDetailResponse extends TopicMasteryItemResponse {
  recent_mistakes: TopicMistakeResponse[];
  source_passages: TopicPassagePreview[];
}

export interface RecommendationResponse {
  id: string;
  topic_id: string;
  topic_name: string;
  document_id: string;
  document_title: string;
  kind: string;
  status: "active" | "dismissed" | "completed";
  priority_score: number;
  mastery: number;
  n_questions: number;
  n_attempts: number;
  mastery_before: number | null;
  mastery_after: number | null;
  practice_exam_id: string | null;
  review_passages: TopicPassagePreview[];
  created_at: string;
  updated_at: string;
}

export interface DocumentResponse {
  id: string;
  title: string;
  original_filename: string;
  size_bytes: number;
  page_count: number;
  status: "uploaded" | "processing" | "ready" | "failed";
  error_code: string | null;
  error_message: string | null;
  ocr_page_count: number;
  ocr_warning: string | null;
  created_at: string;
  updated_at: string;
  latest_job: ProcessingJobResponse | null;
}

export interface DocumentDetailResponse extends DocumentResponse {
  chunk_count: number;
  topic_count: number;
  jobs: ProcessingJobResponse[];
}

export interface DocumentStatusResponse {
  id: string;
  status: "uploaded" | "processing" | "ready" | "failed";
  page_count: number;
  ocr_page_count: number;
  ocr_warning: string | null;
  error_code: string | null;
  error_message: string | null;
  latest_job: ProcessingJobResponse | null;
}

export interface DocumentListResponse {
  items: DocumentResponse[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface DocumentPageResponse {
  document_id: string;
  page_number: number;
  text: string;
  extraction_method: "native" | "ocr";
  ocr_confidence: number | null;
  char_count: number;
}

export interface TopicResponse {
  id: string;
  document_id: string;
  parent_id: string | null;
  name: string;
  slug: string;
  order_index: number;
  source: "auto" | "user";
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatCitation {
  source_label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number;
  page_end: number;
  excerpt: string;
  extraction_method: string;
}

export interface ChatMessageResponse {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  status: "streaming" | "completed" | "insufficient_evidence" | "error";
  model: string | null;
  citations_json: ChatCitation[] | null;
  retrieval_json: Record<string, unknown> | null;
  prompt_version: string | null;
  created_at: string;
}

export interface ChatSessionResponse {
  id: string;
  title: string;
  document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface ChatSessionListResponse {
  items: ChatSessionResponse[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ChatSessionDetailResponse extends ChatSessionResponse {
  messages: ChatMessageResponse[];
  suggested_questions: string[];
}

export interface DifficultyMix {
  easy: number;
  medium: number;
  hard: number;
}

export interface QuestionOption {
  key: string;
  text: string;
}

export interface QuestionSourceResponse {
  id: string;
  document_id: string | null;
  chunk_id: string | null;
  document_title: string;
  document_available: boolean;
  page_start: number;
  page_end: number;
  supporting_quote: string;
}

export interface ExamQuestionPublicResponse {
  id: string;
  exam_id: string;
  position: number;
  type: string;
  prompt: string;
  options: QuestionOption[];
  difficulty: "easy" | "medium" | "hard";
  topic_id: string | null;
  topic_name: string | null;
  marks: number;
  status: string;
  verifier_passed: boolean;
  sources: QuestionSourceResponse[];
}

export interface ExamGenerationReport {
  stage?: string;
  progress?: number;
  requested?: number;
  accepted?: number;
  completed_slots?: number;
  total_slots?: number;
  rounds_run?: number;
  rejected_by_reason?: Record<string, number>;
  error?: string;
}

export interface ExamResponse {
  id: string;
  title: string;
  mode: "standard" | "practice";
  settings_json: {
    document_ids?: string[];
    topic_ids?: string[];
    question_count?: number;
    difficulty_mix?: DifficultyMix;
    duration_minutes?: number | null;
    marks_per_question?: number;
    negative_marking?: boolean;
    recommendation_id?: string | null;
  };
  status: "generating" | "draft" | "published" | "failed";
  generation_report_json: ExamGenerationReport | null;
  version: number;
  published_at: string | null;
  question_count: number;
  created_at: string;
  updated_at: string;
}

export interface ExamDetailResponse extends ExamResponse {
  questions: ExamQuestionPublicResponse[];
}

export interface ExamStatusResponse {
  id: string;
  status: "generating" | "draft" | "published" | "failed";
  version: number;
  generation_report_json: ExamGenerationReport | null;
  question_count: number;
}

export interface ExamListResponse {
  items: ExamResponse[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface AttemptAnswerStateResponse {
  question_id: string;
  selected_key: string | null;
  flagged: boolean;
  time_spent_ms: number;
  answered_at: string | null;
}

export interface AttemptDetailResponse {
  id: string;
  exam_id: string;
  exam_title: string;
  exam_mode: string;
  status: "in_progress" | "submitted" | "expired";
  started_at: string;
  deadline_at: string | null;
  submitted_at: string | null;
  server_now: string;
  remaining_seconds: number | null;
  score: number | null;
  max_score: number;
  questions: ExamQuestionPublicResponse[];
  answers: AttemptAnswerStateResponse[];
}

export interface AttemptSummaryResponse {
  id: string;
  exam_id: string;
  status: "in_progress" | "submitted" | "expired";
  started_at: string;
  deadline_at: string | null;
  submitted_at: string | null;
  score: number | null;
  max_score: number;
}

export interface AttemptQuestionResultResponse {
  id: string;
  position: number;
  prompt: string;
  options: QuestionOption[];
  difficulty: string;
  topic_id: string | null;
  topic_name: string | null;
  marks: number;
  selected_key: string | null;
  correct_key: string;
  is_correct: boolean;
  marks_awarded: number;
  flagged: boolean;
  time_spent_ms: number;
  explanation: string;
  sources: QuestionSourceResponse[];
}

export interface TopicBreakdownItem {
  topic_id: string | null;
  topic_name: string;
  total_questions: number;
  correct_count: number;
  accuracy: number;
  score: number;
  max_score: number;
}

export interface PreviousAttemptComparison {
  previous_attempt_id: string;
  previous_score: number;
  previous_max_score: number;
  previous_percentage: number;
  percentage_delta: number;
  submitted_at: string;
}

export interface AttemptResultResponse {
  id: string;
  exam_id: string;
  exam_title: string;
  exam_mode: string;
  status: string;
  started_at: string;
  submitted_at: string;
  time_taken_seconds: number;
  score: number;
  max_score: number;
  percentage: number;
  correct_count: number;
  incorrect_count: number;
  unanswered_count: number;
  total_questions: number;
  scoring_note: string;
  questions: AttemptQuestionResultResponse[];
  topic_breakdown: TopicBreakdownItem[];
  previous_attempt: PreviousAttemptComparison | null;
}

export interface NextStepAction {
  kind: string;
  title: string;
  description: string;
  cta_label: string;
  href: string;
  recommendation_id: string | null;
}

export interface AttemptTrendPoint {
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  percentage: number;
  score: number;
  max_score: number;
  submitted_at: string;
}

export interface RecentDocumentItem {
  id: string;
  title: string;
  status: "uploaded" | "processing" | "ready" | "failed";
  page_count: number;
  created_at: string;
}

export interface RecentExamItem {
  id: string;
  title: string;
  status: "generating" | "draft" | "published" | "failed";
  mode: "standard" | "practice";
  question_count: number;
  created_at: string;
}

export interface RecentChatItem {
  id: string;
  title: string;
  updated_at: string;
}

export interface ProgressOverviewResponse {
  total_documents: number;
  ready_documents: number;
  total_exams: number;
  completed_attempts: number;
  average_percentage: number | null;
  topics_strong: number;
  topics_developing: number;
  topics_needs_revision: number;
  topics_not_enough_data: number;
  next_step: NextStepAction;
  in_progress_attempt_id: string | null;
  in_progress_exam_title: string | null;
  score_trend: AttemptTrendPoint[];
  recent_documents: RecentDocumentItem[];
  recent_exams: RecentExamItem[];
  recent_chats: RecentChatItem[];
}

export interface TopicMasteryItemResponse {
  topic_id: string;
  topic_name: string;
  document_id: string;
  document_title: string;
  alpha: number;
  beta: number;
  n_questions: number;
  n_attempts: number;
  accuracy: number | null;
  mastery: number;
  label: "not_enough_data" | "needs_revision" | "developing" | "strong";
  trend_direction: "up" | "down" | "flat";
  trend_delta: number;
  last_practiced_at: string | null;
}

export interface TopicMistakeResponse {
  attempt_id: string;
  exam_id: string;
  exam_title: string;
  question_id: string;
  prompt: string;
  selected_key: string | null;
  correct_key: string;
  explanation: string;
  submitted_at: string;
  sources: QuestionSourceResponse[];
}

export interface TopicPassagePreview {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number;
  page_end: number;
  excerpt: string;
  extraction_method: string;
}

export interface TopicMasteryDetailResponse extends TopicMasteryItemResponse {
  recent_mistakes: TopicMistakeResponse[];
  source_passages: TopicPassagePreview[];
}

export interface RecommendationResponse {
  id: string;
  topic_id: string;
  topic_name: string;
  document_id: string;
  document_title: string;
  kind: string;
  status: "active" | "dismissed" | "completed";
  priority_score: number;
  mastery: number;
  n_questions: number;
  n_attempts: number;
  mastery_before: number | null;
  mastery_after: number | null;
  practice_exam_id: string | null;
  review_passages: TopicPassagePreview[];
  created_at: string;
  updated_at: string;
}
