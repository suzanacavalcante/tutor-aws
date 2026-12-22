// Espelho dos contratos da agent-api (`ChatResponse`) e da study-api (`ProgressOut`, que a
// agent-api repassa). Camada `domain` do frontend (D-38): sem `react` nem `next`.

export type DomainId = string;
export type TopicId = string;
export type MockExamKind = "full" | "domain";
export type ReadinessLevel = "inicial" | "em_progresso" | "quase_pronto";
export type DomainBand = "forte" | "atencao" | "fraco";

/** Corpo que o navegador envia a `POST /api/chat`. */
export interface ChatRequest {
  message: string;
  user_id?: string;
  thread_id?: string;
}

export interface ChatResponse {
  thread_id: string;
  reply: string;
  tools_used: string[];
  user_id?: string;
}

export interface ApiError {
  detail: string;
}

export interface DomainProgress {
  domain: DomainId;
  name_pt: string;
  answered: number;
  correct: number;
  accuracy_pct: number;
}

export interface TopicProgress {
  topic: TopicId;
  domain: DomainId;
  name_pt: string;
  answered: number;
  correct: number;
  accuracy_pct: number;
  avg_response_time_seconds: number | null;
}

export interface WeakPoint {
  kind: "domain" | "topic";
  id: string;
  name_pt: string;
  answered: number;
  accuracy_pct: number;
}

export interface ReviewQueuePreviewItem {
  question_id: string;
  domain: DomainId;
  topic: TopicId;
  due_at: string;
}

export interface ActiveMockExam {
  id: string;
  kind: MockExamKind;
  domain: DomainId | null;
  started_at: string;
  deadline_at: string | null;
}

export interface DomainResult {
  domain: DomainId;
  name_pt: string;
  correct: number;
  total: number;
  accuracy_pct: number;
  band: DomainBand;
  low_sample_warning: boolean;
}

export interface MockExamHistoryItem {
  id: string;
  kind: MockExamKind;
  domain: DomainId | null;
  finished_at: string;
  score_pct: number;
  estimated_scaled_score: number | null;
  estimate_warning: string | null;
  passed: boolean | null;
  repeated_scored_count: number | null;
  repeated_warning: string | null;
  by_domain: DomainResult[];
}

export type PlanMode = "sem_data" | "prova_passada" | "diario" | "semanal";
export type PlanStatus = "a_estudar" | "revisar" | "visto";
export type PlanReason = "novo" | "pouca_pratica" | "acuracia_baixa" | "revisao_vencida" | "dominado";

export interface PlanItem {
  topic: TopicId;
  domain: DomainId;
  name_pt: string;
  status: PlanStatus;
  reason: PlanReason;
  answered: number;
  accuracy_pct: number;
}

export interface PlanPeriod {
  kind: "dia" | "semana";
  index: number;
  items: PlanItem[];
}

/** Cronograma calculado pela study-api (RF-37, ADR-0018); o frontend só exibe. */
export interface StudyPlan {
  mode: PlanMode;
  days_to_exam: number | null;
  horizon_weeks: number | null;
  summary: { total: number; seen: number; to_review: number; to_study: number; unscheduled: number };
  periods: PlanPeriod[];
  unscheduled: PlanItem[];
  covered: PlanItem[];
  notice: string | null;
}

export interface Progress {
  user_id: string;
  total_answered: number;
  overall_accuracy_pct: number | null;
  mock_pass_rate_pct: number | null;
  days_to_exam: number | null;
  exam_date_passed: boolean;
  readiness: ReadinessLevel;
  by_domain: DomainProgress[];
  by_topic: TopicProgress[];
  weak_points: WeakPoint[];
  weak_points_message: string | null;
  due_reviews_count: number;
  due_reviews_preview: ReviewQueuePreviewItem[];
  active_mock_exam: ActiveMockExam | null;
  mock_history: MockExamHistoryItem[];
  server_time: string;
  /** Ausente se a agent-api for de uma versão anterior ao cronograma. */
  study_plan?: StudyPlan;
}
