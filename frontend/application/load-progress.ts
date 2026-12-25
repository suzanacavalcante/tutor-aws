// Caso de uso: obter o progresso do aluno para o painel. Os cálculos (acerto, prontidão,
// cronograma) são da study-api; aqui só se vira estado de tela. Sem React, DOM nem `infrastructure`.

import type { ProgressClientResult } from "@/lib/client-results";
import type { ProgressState } from "@/lib/progress-state";

export async function loadProgress(
  userId: string,
  deps: { fetchProgress: (userId: string) => Promise<ProgressClientResult> },
): Promise<ProgressState> {
  const result = await deps.fetchProgress(userId);
  return result.ok ? { status: "ready", progress: result.progress } : { status: "error", message: result.message };
}
