import type { PlanItem, StudyPlan } from "@/lib/types";
import { vi } from "vitest";

export function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(typeof body === "string" ? body : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}

export function mockFetch(implementation: (url: string, init: RequestInit) => Promise<Response>) {
  const mock = vi.fn(implementation);
  vi.stubGlobal("fetch", mock);
  return mock;
}

export const THREAD_ID = "3f2b8c1a-9d4e-4f6a-8b2c-1e5d7a9c0b34";

export const PROGRESS = {
  user_id: "aluno-1",
  total_answered: 3,
  overall_accuracy_pct: 66.7,
  mock_pass_rate_pct: null,
  days_to_exam: null,
  exam_date_passed: false,
  readiness: "inicial",
  by_domain: [],
  by_topic: [],
  weak_points: [],
  weak_points_message: null,
  due_reviews_count: 1,
  due_reviews_preview: [{ question_id: "q1", domain: "cloud_concepts", topic: "t", due_at: "2026-12-17T00:00:00Z" }],
  active_mock_exam: null,
  mock_history: [],
  server_time: "2026-12-17T12:00:00Z",
};

export const item = (over: Partial<PlanItem> = {}): PlanItem => ({
  topic: "storage_services",
  domain: "cloud_technology_services",
  name_pt: "Serviços de armazenamento",
  status: "revisar",
  reason: "acuracia_baixa",
  answered: 10,
  accuracy_pct: 30,
  ...over,
});

export const PLAN: StudyPlan = {
  mode: "semanal",
  days_to_exam: 20,
  horizon_weeks: 3,
  summary: { total: 19, seen: 1, to_review: 1, to_study: 17, unscheduled: 0 },
  periods: [
    { kind: "semana", index: 1, items: [item(), item({ topic: "network_services", name_pt: "Rede", status: "a_estudar", reason: "novo", answered: 0, accuracy_pct: 0 })] },
    { kind: "semana", index: 2, items: [item({ topic: "cloud_benefits", name_pt: "Benefícios", status: "a_estudar", reason: "pouca_pratica", answered: 1, accuracy_pct: 100 })] },
  ],
  unscheduled: [],
  covered: [item({ topic: "cloud_economics", name_pt: "Economia da nuvem", status: "visto", reason: "dominado", answered: 12, accuracy_pct: 91.6 })],
  notice: null,
};

