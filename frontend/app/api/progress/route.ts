import { callAgentApi, TIMEOUTS } from "@/infrastructure/agent-api";
import { parseProgress } from "@/lib/responses";
import { parseUserId } from "@/lib/validation";

import { fail, relay, requestIdFrom } from "../_shared/http";
import { limitProgress, recordNotFound } from "../_shared/limits";

export async function GET(request: Request): Promise<Response> {
  const requestId = requestIdFrom(request);

  const limited = limitProgress(request, requestId);
  if (limited) return limited;

  const values = new URL(request.url).searchParams.getAll("user_id");
  const userId = parseUserId(values.length === 1 ? values[0] : undefined);
  if (!userId.ok) return fail(422, userId.detail, requestId);

  const result = await callAgentApi(`/progress/${encodeURIComponent(userId.value)}`, {
    timeout: TIMEOUTS.progress,
    requestId,
  });
  if (result.kind === "response" && result.status === 404) recordNotFound(request);
  return relay(result, parseProgress, { route: "/api/progress", requestId });
}
