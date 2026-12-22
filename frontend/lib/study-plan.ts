// Confere o cronograma recebido antes de exibi-lo: o texto vai à tela e a estrutura guia o
// layout, então um formato inesperado vira "indisponível" em vez de quebrar o painel.

import type { PlanItem, PlanMode, PlanReason, PlanStatus, StudyPlan } from "./types";
import { isRecord } from "./validation";

const MODES: readonly PlanMode[] = ["sem_data", "prova_passada", "diario", "semanal"];
const STATUSES: readonly PlanStatus[] = ["a_estudar", "revisar", "visto"];
const REASONS: readonly PlanReason[] = ["novo", "pouca_pratica", "acuracia_baixa", "revisao_vencida", "dominado"];
const MAX_ITEMS = 100;

const isCount = (value: unknown): value is number => typeof value === "number" && Number.isInteger(value) && value >= 0;
const isText = (value: unknown, max = 200): value is string => typeof value === "string" && value.length <= max;
const oneOf = <T extends string>(values: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (values as readonly string[]).includes(value);

function parseItem(value: unknown): PlanItem | null {
  if (!isRecord(value)) return null;
  const { topic, domain, name_pt, status, reason, answered, accuracy_pct } = value;
  if (!isText(topic, 64) || !isText(domain, 64) || !isText(name_pt)) return null;
  if (!oneOf(STATUSES, status) || !oneOf(REASONS, reason) || !isCount(answered)) return null;
  if (typeof accuracy_pct !== "number" || accuracy_pct < 0 || accuracy_pct > 100) return null;
  return { topic, domain, name_pt, status, reason, answered, accuracy_pct };
}

function parseItems(value: unknown): PlanItem[] | null {
  if (!Array.isArray(value) || value.length > MAX_ITEMS) return null;
  const items = value.map(parseItem);
  return items.every((item) => item !== null) ? items : null;
}

/** `null` quando fora do contrato. */
export function parseStudyPlan(value: unknown): StudyPlan | null {
  if (!isRecord(value) || !oneOf(MODES, value.mode)) return null;
  const { days_to_exam, horizon_weeks, summary, periods, notice } = value;
  if (days_to_exam !== null && !isCount(days_to_exam)) return null;
  if (horizon_weeks !== null && !isCount(horizon_weeks)) return null;
  if (notice !== null && !isText(notice, 500)) return null;
  if (!isRecord(summary)) return null;
  const { total, seen, to_review, to_study, unscheduled: unscheduledCount } = summary;
  if (![total, seen, to_review, to_study, unscheduledCount].every(isCount)) return null;
  if (!Array.isArray(periods) || periods.length > MAX_ITEMS) return null;

  const parsedPeriods: StudyPlan["periods"] = [];
  for (const period of periods) {
    if (!isRecord(period) || (period.kind !== "dia" && period.kind !== "semana") || !isCount(period.index)) return null;
    const items = parseItems(period.items);
    if (!items) return null;
    parsedPeriods.push({ kind: period.kind, index: period.index, items });
  }
  const unscheduled = parseItems(value.unscheduled);
  const covered = parseItems(value.covered);
  if (!unscheduled || !covered) return null;

  return {
    mode: value.mode,
    days_to_exam,
    horizon_weeks,
    summary: { total, seen, to_review, to_study, unscheduled: unscheduledCount },
    periods: parsedPeriods,
    unscheduled,
    covered,
    notice,
  } as StudyPlan;
}

export type PlanState =
  | { status: "loading" }
  | { status: "ready"; plan: StudyPlan }
  | { status: "unavailable" }
  | { status: "error"; message: string };

export const STATUS_LABEL: Record<PlanStatus, string> = {
  a_estudar: "A estudar",
  revisar: "Revisar",
  visto: "Visto",
};

/** Motivo em português, só com números que já estão no item. */
export function reasonText(item: PlanItem): string {
  switch (item.reason) {
    case "novo":
      return "tópico novo";
    case "pouca_pratica":
      return `pouca prática (${item.answered} ${item.answered === 1 ? "resposta" : "respostas"})`;
    case "acuracia_baixa":
      return `acerto de ${Math.round(item.accuracy_pct)}% em ${item.answered} respostas`;
    case "revisao_vencida":
      return "revisão vencida";
    case "dominado":
      return `acerto de ${Math.round(item.accuracy_pct)}% em ${item.answered} respostas`;
  }
}

export function periodTitle(kind: "dia" | "semana", index: number): string {
  return `${kind === "dia" ? "Dia" : "Semana"} ${index}`;
}
