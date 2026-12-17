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
