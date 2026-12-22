// Caso de uso: obter o cronograma do aluno. O cálculo é da study-api (ADR-0018); aqui só se
// transforma a resposta em um estado de tela. Sem React, sem DOM, sem `infrastructure`.

import type { ProgressClientResult } from "@/lib/client-results";
import { parseStudyPlan, type PlanState } from "@/lib/study-plan";

export async function loadStudyPlan(
  userId: string,
  deps: { fetchProgress: (userId: string) => Promise<ProgressClientResult> },
): Promise<PlanState> {
  const result = await deps.fetchProgress(userId);
  if (!result.ok) return { status: "error", message: result.message };
  // sem `study_plan` (serviço mais antigo) ou fora do contrato: o painel diz que não há plano
  const plan = parseStudyPlan(result.progress.study_plan);
  return plan ? { status: "ready", plan } : { status: "unavailable" };
}
