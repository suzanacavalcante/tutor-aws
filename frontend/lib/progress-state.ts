import { parseStudyPlan, type PlanState } from "./study-plan";
import type { Progress } from "./types";

/** Estado do painel: o progresso inteiro (e o cronograma que vem nele) numa só busca. */
export type ProgressState =
  | { status: "loading" }
  | { status: "ready"; progress: Progress }
  | { status: "error"; message: string };

/** O cronograma é um campo do progresso (ADR-0018): deriva o estado dele do estado do painel. */
export function planStateOf(state: ProgressState): PlanState {
  if (state.status !== "ready") return state;
  const plan = parseStudyPlan(state.progress.study_plan);
  return plan ? { status: "ready", plan } : { status: "unavailable" };
}
