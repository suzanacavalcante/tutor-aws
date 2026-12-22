import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { loadStudyPlan } from "@/application/load-study-plan";
import { StudyPlanView } from "@/components/StudyPlanView";
import { fetchProgress } from "@/infrastructure/progress-client";
import { parseStudyPlan, periodTitle, reasonText, type PlanState } from "@/lib/study-plan";
import type { PlanItem, StudyPlan } from "@/lib/types";

import { jsonResponse, PROGRESS } from "./helpers";

const item = (over: Partial<PlanItem> = {}): PlanItem => ({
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

const html = (state: PlanState) => renderToStaticMarkup(<StudyPlanView state={state} onRetry={vi.fn()} />);

describe("parseStudyPlan", () => {
  it("aceita um plano válido", () => {
    expect(parseStudyPlan(PLAN)).toEqual(PLAN);
  });

  it.each([
    ["nulo", null],
    ["modo desconhecido", { ...PLAN, mode: "x" }],
    ["estado de tópico desconhecido", { ...PLAN, covered: [{ ...item(), status: "x" }] }],
    ["motivo desconhecido", { ...PLAN, covered: [{ ...item(), reason: "x" }] }],
    ["acerto fora de 0 a 100", { ...PLAN, covered: [item({ accuracy_pct: 101 })] }],
    ["resumo incompleto", { ...PLAN, summary: { total: 1 } }],
    ["período sem tipo", { ...PLAN, periods: [{ index: 1, items: [] }] }],
    ["itens que não são lista", { ...PLAN, unscheduled: "x" }],
    ["lista enorme", { ...PLAN, covered: Array.from({ length: 101 }, () => item()) }],
    ["nome longo demais", { ...PLAN, covered: [item({ name_pt: "x".repeat(201) })] }],
    ["notice com tipo errado", { ...PLAN, notice: 3 }],
  ])("recusa %s", (_label, value) => {
    expect(parseStudyPlan(value)).toBeNull();
  });
});

describe("texto do cronograma", () => {
  it("títulos de período", () => {
    expect(periodTitle("dia", 2)).toBe("Dia 2");
    expect(periodTitle("semana", 1)).toBe("Semana 1");
  });

  it("motivos em português", () => {
    expect(reasonText(item({ reason: "novo" }))).toBe("tópico novo");
    expect(reasonText(item({ reason: "pouca_pratica", answered: 1 }))).toBe("pouca prática (1 resposta)");
    expect(reasonText(item({ reason: "pouca_pratica", answered: 2 }))).toBe("pouca prática (2 respostas)");
    expect(reasonText(item({ reason: "acuracia_baixa", accuracy_pct: 33.4 }))).toBe("acerto de 33% em 10 respostas");
    expect(reasonText(item({ reason: "revisao_vencida" }))).toBe("revisão vencida");
  });
});

describe("StudyPlanView", () => {
  it("estados de tela: carregando, erro com nova tentativa e indisponível", () => {
    expect(html({ status: "loading" })).toMatch(/role="status"[^>]*>Carregando/);
    const error = html({ status: "error", message: "Falhou." });
    expect(error).toMatch(/role="alert"/);
    expect(error).toContain("Tentar de novo");
    expect(html({ status: "unavailable" })).toContain("não está disponível");
  });

  it("resumo e períodos com o estado dos tópicos por texto", () => {
    const out = html({ status: "ready", plan: PLAN });
    expect(out).toContain("<strong>1</strong> de 19 tópicos vistos");
    expect(out).toContain("Semana 1");
    expect(out).toContain("Semana 2");
    for (const label of ["A estudar", "Revisar", "Visto"]) expect(out).toContain(`>${label}<`);
    expect(out).toContain("tópico novo");
    expect(out).toContain("acerto de 30% em 10 respostas");
  });

  it("já visto fica recolhido em um details fechado", () => {
    const out = html({ status: "ready", plan: PLAN });
    expect(out).toMatch(/<details class="plan-covered">/);
    expect(out).not.toMatch(/<details[^>]*\sopen/);
    expect(out).toContain("Já visto (1)");
    expect(out).toContain("Economia da nuvem");
  });

  it("mostra o aviso do plano e o que não cabe no prazo", () => {
    const plan = { ...PLAN, mode: "diario" as const, notice: "Poucos dias.", unscheduled: [item({ name_pt: "Fora" })] };
    const out = html({ status: "ready", plan });
    expect(out).toContain("Poucos dias.");
    expect(out).toContain("Não cabe no prazo (1)");
    expect(out).toContain("Fora");
  });

  it("sem períodos nem itens (prova passada, tudo visto) mostra só resumo e aviso", () => {
    const out = html({ status: "ready", plan: { ...PLAN, periods: [], covered: [], notice: "A prova já passou." } });
    expect(out).toContain("A prova já passou.");
    expect(out).not.toContain("plan-period");
    expect(out).not.toContain("<details");
  });

  it("texto do plano é escapado", () => {
    const plan = { ...PLAN, notice: "<img src=x onerror=1>", periods: [{ kind: "dia" as const, index: 1, items: [item({ name_pt: "<script>1</script>" })] }] };
    const out = html({ status: "ready", plan });
    expect(out).not.toContain("<img");
    expect(out).not.toContain("<script");
  });

  it("nunca mostra número que não veio do plano nem gabarito", () => {
    const out = html({ status: "ready", plan: PLAN });
    expect(out).not.toMatch(/correct_keys|explanation|why_wrong/);
  });
});

describe("loadStudyPlan", () => {
  const ok = (study_plan?: unknown) => async () => ({ ok: true as const, progress: { ...PROGRESS, study_plan } as never });

  it("plano válido vira ready", async () => {
    expect(await loadStudyPlan("u", { fetchProgress: ok(PLAN) })).toEqual({ status: "ready", plan: PLAN });
  });

  it("sem study_plan ou fora do contrato vira unavailable", async () => {
    expect(await loadStudyPlan("u", { fetchProgress: ok(undefined) })).toEqual({ status: "unavailable" });
    expect(await loadStudyPlan("u", { fetchProgress: ok({ mode: "x" }) })).toEqual({ status: "unavailable" });
  });

  it("falha do cliente vira error com a mensagem", async () => {
    const state = await loadStudyPlan("u", { fetchProgress: async () => ({ ok: false, message: "fora do ar" }) });
    expect(state).toEqual({ status: "error", message: "fora do ar" });
  });

  it("repassa o código do aluno", async () => {
    const spy = vi.fn(ok(PLAN));
    await loadStudyPlan("ana-1", { fetchProgress: spy });
    expect(spy).toHaveBeenCalledWith("ana-1");
  });
});

describe("fetchProgress", () => {
  it("200: devolve o progresso conferido, com o código codificado", async () => {
    const f = vi.fn(async () => jsonResponse(200, { ...PROGRESS, study_plan: PLAN }));
    const r = await fetchProgress("a b", f);
    expect(r.ok && r.progress.study_plan).toEqual(PLAN);
    expect((f.mock.calls[0] as unknown as [string])[0]).toBe("/api/progress?user_id=a%20b");
  });

  it("erro usa o detail (limitado) ou a mensagem padrão", async () => {
    const r1 = await fetchProgress("u", async () => jsonResponse(503, { detail: "x".repeat(900) }));
    expect(r1.ok === false && r1.message.length).toBe(500);
    const r2 = await fetchProgress("u", async () => new Response("<html>", { status: 502 }));
    expect(r2.ok === false && r2.message).toMatch(/cronograma/);
  });

  it("200 fora do contrato e falha de rede viram erro sem vazar a exceção", async () => {
    expect((await fetchProgress("u", async () => jsonResponse(200, { x: 1 }))).ok).toBe(false);
    const r = await fetchProgress("u", async () => {
      throw new TypeError("http://secreto");
    });
    expect(JSON.stringify(r)).not.toContain("secreto");
  });

  it("aplica o prazo de 25 s", async () => {
    const spy = vi.spyOn(AbortSignal, "timeout");
    await fetchProgress("u", () => Promise.reject(new DOMException("t", "TimeoutError")));
    expect(spy).toHaveBeenCalledWith(25_000);
    spy.mockRestore();
  });
});
