import type { ChatResponse, Progress } from "./types";
import { isRecord } from "./validation";

/** `null` quando fora do contrato. Os campos do eval (`tool_calls`...) ficam de fora. */
export function parseChatResponse(body: unknown): ChatResponse | null {
  if (!isRecord(body)) return null;
  const { thread_id, reply, tools_used, user_id } = body;
  if (typeof thread_id !== "string" || typeof reply !== "string") return null;
  if (!Array.isArray(tools_used) || !tools_used.every((tool) => typeof tool === "string")) return null;
  const response: ChatResponse = { thread_id, reply, tools_used };
  if (typeof user_id === "string") response.user_id = user_id;
  return response;
}

type Check = (value: unknown) => boolean;

const text: Check = (value) => typeof value === "string";
const count: Check = (value) => typeof value === "number";
const flag: Check = (value) => typeof value === "boolean";
const list: Check = (value) => Array.isArray(value);
const optional =
  (check: Check): Check =>
  (value) =>
    value === undefined || check(value);
const orNull =
  (check: Check): Check =>
  (value) =>
    value === null || check(value);

// O `Record<keyof Progress, ...>` faz o typecheck falhar se um campo do tipo ficar sem conferência.
// Só o primeiro nível é conferido; o conteúdo vem validado pela study-api.
const PROGRESS_FIELDS: Record<keyof Progress, Check> = {
  user_id: text,
  total_answered: count,
  overall_accuracy_pct: orNull(count),
  mock_pass_rate_pct: orNull(count),
  days_to_exam: orNull(count),
  exam_date_passed: flag,
  readiness: text,
  by_domain: list,
  by_topic: list,
  weak_points: list,
  weak_points_message: orNull(text),
  due_reviews_count: count,
  due_reviews_preview: list,
  active_mock_exam: orNull(isRecord),
  mock_history: list,
  server_time: text,
  study_plan: optional(isRecord),
};

export function parseProgress(body: unknown): Progress | null {
  if (!isRecord(body)) return null;
  const entries = Object.entries(PROGRESS_FIELDS);
  if (!entries.every(([name, check]) => check(body[name]))) return null;
  // campo opcional ausente fica de fora (JSON.stringify descartaria o `undefined`, mas assim é explícito)
  return Object.fromEntries(entries.filter(([name]) => body[name] !== undefined).map(([name]) => [name, body[name]])) as unknown as Progress;
}
