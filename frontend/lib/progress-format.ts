// Formatação e cálculo do painel de progresso: funções puras, sem DOM e sem relógio do navegador
// (a referência de tempo é o `server_time` que veio do progresso, D-07/D-49).

import type { DomainBand, ReadinessLevel } from "./types";

const NUMBER = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

/** `73,3%`; `null` (sem dados) vira "sem dados". Aceita 0 a 100. */
export function formatPct(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return "sem dados";
  return `${NUMBER.format(value)}%`;
}

/** Largura da barra (0 a 100), limitada, para nunca estourar o contêiner. */
export function barWidth(value: number | null): number {
  if (value === null || !Number.isFinite(value)) return 0;
  return Math.min(100, Math.max(0, value));
}

/** Contagem regressiva até a prova a partir de `days_to_exam` (D-49); `passed` vem da study-api. */
export function countdownText(daysToExam: number | null, examDatePassed: boolean): string {
  if (examDatePassed) return "A prova já passou. Informe uma nova data ao tutor.";
  if (daysToExam === null) return "Sem data da prova cadastrada. Informe a data ao tutor.";
  if (daysToExam === 0) return "A prova é hoje.";
  if (daysToExam === 1) return "Falta 1 dia para a prova.";
  return `Faltam ${daysToExam} dias para a prova.`;
}

/**
 * Segundos que restam entre `server_time` e `deadline_at` (ambos do servidor). `null` sem prazo ou
 * com data inválida; nunca negativo.
 */
export function remainingSeconds(deadlineAt: string | null, serverTime: string): number | null {
  if (deadlineAt === null) return null;
  const deadline = Date.parse(deadlineAt);
  const now = Date.parse(serverTime);
  if (Number.isNaN(deadline) || Number.isNaN(now)) return null;
  return Math.max(0, Math.floor((deadline - now) / 1000));
}

/** `1 h 05 min`, `42 min`, `menos de 1 min`. */
export function formatRemaining(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  if (minutes < 1) return "menos de 1 min";
  const hours = Math.floor(minutes / 60);
  if (hours < 1) return `${minutes} min`;
  return `${hours} h ${String(minutes % 60).padStart(2, "0")} min`;
}

/** Média de tempo por questão: `45 s` ou `1 min 20 s`; `null` vira "sem dados". */
export function formatAvgTime(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return "sem dados";
  const total = Math.round(seconds);
  if (total < 60) return `${total} s`;
  return `${Math.floor(total / 60)} min ${String(total % 60).padStart(2, "0")} s`;
}

/** Data `dd/mm/aaaa` no fuso de Brasília (o do exame); `""` se a data for inválida. */
export function formatDate(iso: string): string {
  const time = Date.parse(iso);
  if (Number.isNaN(time)) return "";
  return new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo", dateStyle: "short" }).format(time);
}

export const BAND_LABEL: Record<DomainBand, string> = { forte: "Forte", atencao: "Atenção", fraco: "Fraco" };
export const READINESS_LABEL: Record<ReadinessLevel, string> = {
  inicial: "Inicial",
  em_progresso: "Em progresso",
  quase_pronto: "Quase pronto",
};

export function plural(count: number, one: string, many: string): string {
  return count === 1 ? one : many;
}
