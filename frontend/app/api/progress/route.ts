import { callAgentApi, TIMEOUTS } from "@/infrastructure/agent-api";
import { parseProgress } from "@/lib/responses";
import { parseUserId } from "@/lib/validation";

import { fail, relay, requestIdFrom } from "../_shared/http";

export async function GET(request: Request): Promise<Response> {
  const requestId = requestIdFrom(request);

  const values = new URL(request.url).searchParams.getAll("user_id");
  const userId = parseUserId(values.length === 1 ? values[0] : undefined);
  if (!userId.ok) return fail(422, userId.detail, requestId);

  const result = await callAgentApi(`/progress/${encodeURIComponent(userId.value)}`, {
    timeout: TIMEOUTS.progress,
    requestId,
  });
  return relay(result, parseProgress, { route: "/api/progress", requestId });
}
