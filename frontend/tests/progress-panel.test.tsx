import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ProgressPanel } from "@/components/ProgressPanel";
import type { ProgressState } from "@/lib/progress-state";
import type { MockExamHistoryItem, Progress } from "@/lib/types";

import { PLAN, PROGRESS } from "./helpers";

const DOMAIN = (domain: string, name_pt: string, answered: number, correct: number, accuracy_pct: number) => ({
  domain,
  name_pt,
  answered,
  correct,
  accuracy_pct,
});

const BY_DOMAIN = [
  DOMAIN("cloud_concepts", "Conceitos de Nuvem", 30, 22, 73.33),
  DOMAIN("security_compliance", "Segurança e Conformidade", 0, 0, 0),
  DOMAIN("cloud_technology_services", "Tecnologia e Serviços de Nuvem", 12, 12, 100),
  DOMAIN("billing_pricing_support", "Cobrança, Preços e Suporte", 4, 1, 25),
];

const FULL: MockExamHistoryItem = {
  id: "m1",
  kind: "full",
  domain: null,
  finished_at: "2026-12-20T15:00:00Z",
  score_pct: 80,
  estimated_scaled_score: 820,
  estimate_warning: "Nota estimada (escala 100-1000, cálculo linear sobre as 50 questões pontuadas). Não é nota oficial da AWS nem previsão de aprovação.",
  passed: true,
  repeated_scored_count: 12,
  repeated_warning: "estimativa menos confiável: questões repetidas",
  by_domain: [
    { domain: "cloud_concepts", name_pt: "Conceitos de Nuvem", correct: 9, total: 10, accuracy_pct: 90, band: "forte", low_sample_warning: false },
    { domain: "billing_pricing_support", name_pt: "Cobrança, Preços e Suporte", correct: 2, total: 5, accuracy_pct: 40, band: "fraco", low_sample_warning: true },
  ],
};

const DOMAIN_EXAM: MockExamHistoryItem = {
  id: "m2",
  kind: "domain",
  domain: "security_compliance",
  finished_at: "2026-12-21T15:00:00Z",
  score_pct: 70,
  estimated_scaled_score: null,
  estimate_warning: "Percentual de acerto do simulado de domínio; não é nota estimada nem previsão de aprovação.",
  passed: null,
  repeated_scored_count: null,
  repeated_warning: null,
  by_domain: [{ domain: "security_compliance", name_pt: "Segurança e Conformidade", correct: 7, total: 10, accuracy_pct: 70, band: "atencao", low_sample_warning: false }],
};

const progress = (over: Partial<Progress> = {}): ProgressState => ({
  status: "ready",
  progress: {
    ...(PROGRESS as unknown as Progress),
    total_answered: 46,
    overall_accuracy_pct: 76.1,
    mock_pass_rate_pct: 50,
    days_to_exam: 12,
    readiness: "em_progresso",
    by_domain: BY_DOMAIN,
    by_topic: [
      { topic: "cloud_benefits", domain: "cloud_concepts", name_pt: "Benefícios da nuvem", answered: 5, correct: 4, accuracy_pct: 80, avg_response_time_seconds: 80 },
      { topic: "storage_services", domain: "cloud_technology_services", name_pt: "Serviços de armazenamento", answered: 0, correct: 0, accuracy_pct: 0, avg_response_time_seconds: null },
    ],
    due_reviews_count: 7,
    due_reviews_preview: [
      { question_id: "q-secreto-1", domain: "cloud_concepts", topic: "cloud_benefits", due_at: "2026-12-20T00:00:00Z" },
      { question_id: "q-secreto-2", domain: "cloud_concepts", topic: "cloud_benefits", due_at: "2026-12-20T01:00:00Z" },
    ],
    active_mock_exam: null,
    mock_history: [FULL, DOMAIN_EXAM],
    server_time: "2026-12-22T15:00:00Z",
    study_plan: PLAN,
    ...over,
  },
});

const html = (state: ProgressState, onRetry?: () => void) => renderToStaticMarkup(<ProgressPanel state={state} onRetry={onRetry} />);
const text = (markup: string) => markup.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

describe("ProgressPanel: estados", () => {
  it("carregando", () => {
    expect(html({ status: "loading" })).toMatch(/role="status"[^>]*>Carregando seu progresso/);
  });

  it("erro com nova tentativa", () => {
    const out = html({ status: "error", message: "Falhou." }, vi.fn());
    expect(out).toMatch(/role="alert"/);
    expect(out).toContain("Tentar de novo");
    expect(out).not.toContain("Acerto por domínio");
  });
});

describe("ProgressPanel: números do progresso", () => {
  const out = text(html(progress()));

  it("questões respondidas, acerto geral, aprovação e prontidão", () => {
    expect(out).toContain("Questões respondidas 46");
    expect(out).toContain("Acerto geral 76,1%");
    expect(out).toContain("Aprovação nos simulados 50%");
    expect(out).toContain("Prontidão Em progresso");
  });

  it("contagem regressiva", () => {
    expect(out).toContain("Faltam 12 dias para a prova.");
  });

  it("barras por domínio com texto (percentual e contagem) e largura", () => {
    expect(out).toContain("Conceitos de Nuvem 73,3% (22 de 30)");
    expect(out).toContain("Tecnologia e Serviços de Nuvem 100% (12 de 12)");
    expect(out).toContain("Segurança e Conformidade sem respostas");
    expect(out).toContain("Só questões pontuadas contam aqui.");
    const widths = [...html(progress()).matchAll(/class="bar-fill" style="width:([\d.]+)%"/g)].map((m) => Number(m[1]));
    expect(widths).toEqual([73.33, 0, 100, 25]);
    expect(html(progress())).toContain('class="bar" aria-hidden="true"');
  });

  it("fila de revisão: contagem e tópicos da prévia, sem repetir nem mostrar questão", () => {
    expect(out).toContain("7 revisões vencidas.");
    expect(html(progress()).match(/<li>Benefícios da nuvem<\/li>/g)).toHaveLength(1); // dois itens da prévia, um tópico
    expect(out).toContain("(mostrando os primeiros da fila)");
    expect(html(progress())).not.toContain("q-secreto");
  });

  it("média de tempo por tópico só dos que têm dado", () => {
    expect(out).toContain("Benefícios da nuvem: 1 min 20 s");
    expect(out).not.toContain("Serviços de armazenamento:");
  });

  it("o cronograma continua no painel", () => {
    expect(out).toContain("Cronograma de estudo");
    expect(out).toContain("Semana 1");
  });

  it("sequência de dias não aparece (o contrato não traz esse dado)", () => {
    expect(out).not.toMatch(/sequência/i);
  });
});

describe("ProgressPanel: rótulos", () => {
  it.each([
    ["inicial", "Inicial"],
    ["em_progresso", "Em progresso"],
    ["quase_pronto", "Quase pronto"],
  ])("prontidão %s", (value, label) => {
    expect(text(html(progress({ readiness: value as never })))).toContain(`Prontidão ${label}`);
  });
});

describe("ProgressPanel: histórico de simulados", () => {
  const out = text(html(progress()));

  it("completo: data, acerto, nota estimada, aprovado, aviso e repetidas", () => {
    expect(out).toContain("20/12/2026 · Completo · acerto 80%");
    expect(out).toContain("Nota estimada: 820 de 1000 · Aprovado");
    expect(out).toContain("50 questões pontuadas");
    expect(out).toContain("12 questões repetidas: estimativa menos confiável: questões repetidas");
  });

  it("faixas por domínio em texto, com aviso de poucas questões", () => {
    expect(out).toContain("Conceitos de Nuvem: Forte (90%)");
    expect(out).toContain("Cobrança, Preços e Suporte: Fraco (40%, poucas questões)");
    expect(out).toContain("Segurança e Conformidade: Atenção (70%)");
  });

  it("domínio: só percentual e faixa, sem nota nem aprovado", () => {
    const domainOnly = text(html(progress({ mock_history: [DOMAIN_EXAM] })));
    expect(domainOnly).toContain("21/12/2026 · Por domínio · acerto 70%");
    expect(domainOnly).not.toContain("Nota estimada:");
    expect(domainOnly).not.toMatch(/Aprovado|Não aprovado/);
    expect(domainOnly).toContain("não é nota estimada nem previsão de aprovação");
    expect(domainOnly).not.toContain("repetida");
  });

  it("reprovado, e repetidas abaixo do limiar sem rótulo", () => {
    const failed = { ...FULL, passed: false, estimated_scaled_score: 640, repeated_scored_count: 3, repeated_warning: null };
    const out2 = text(html(progress({ mock_history: [failed] })));
    expect(out2).toContain("Nota estimada: 640 de 1000 · Não aprovado");
    expect(out2).toContain("3 questões repetidas");
    expect(out2).not.toContain("estimativa menos confiável");
  });

  it("uma repetida no singular", () => {
    expect(text(html(progress({ mock_history: [{ ...FULL, repeated_scored_count: 1, repeated_warning: null }] })))).toContain("1 questão repetida");
  });

  it("nota estimada e aprovado só aparecem no completo, mesmo que o dado venha no de domínio", () => {
    const odd = { ...DOMAIN_EXAM, estimated_scaled_score: 500, passed: true };
    expect(text(html(progress({ mock_history: [odd] })))).not.toMatch(/Nota estimada:|Aprovado/);
  });

  it("sem simulados", () => {
    expect(text(html(progress({ mock_history: [] })))).toContain("Nenhum simulado finalizado ainda.");
  });
});

describe("ProgressPanel: simulado em andamento (tempo pelo server_time)", () => {
  const full = (deadline_at: string | null, kind: "full" | "domain" = "full", domain: string | null = null) => ({
    id: "a1",
    kind,
    domain,
    started_at: "2026-12-22T13:30:00Z",
    deadline_at,
  });
  const panel = (active: ReturnType<typeof full> | null, server_time = "2026-12-22T15:00:00Z") =>
    text(html(progress({ active_mock_exam: active, server_time })));

  it("não aparece sem simulado em andamento", () => {
    expect(panel(null)).not.toContain("Simulado em andamento");
  });

  it("completo: tempo restante calculado com deadline_at e server_time", () => {
    const out = panel(full("2026-12-22T16:05:00Z"));
    expect(out).toContain("Simulado completo em andamento.");
    expect(out).toContain("Tempo restante: 1 h 05 min (na última atualização).");
  });

  it("não depende do relógio do navegador", () => {
    const real = Date.now;
    Date.now = () => Date.parse("2031-01-01T00:00:00Z");
    try {
      expect(panel(full("2026-12-22T15:42:00Z"))).toContain("Tempo restante: 42 min");
    } finally {
      Date.now = real;
    }
  });

  it("prazo vencido", () => {
    expect(panel(full("2026-12-22T14:00:00Z"))).toContain("O prazo acabou; o simulado é enviado automaticamente.");
  });

  it("simulado de domínio nunca mostra tempo restante, mesmo que venha um prazo", () => {
    const out = panel(full("2026-12-22T16:05:00Z", "domain", "security_compliance"));
    expect(out).toContain("Sem prazo.");
    expect(out).not.toContain("Tempo restante");
  });

  it("simulado de domínio: sem prazo, com o nome do domínio", () => {
    const out = panel(full(null, "domain", "security_compliance"));
    expect(out).toContain("Simulado por domínio: Segurança e Conformidade em andamento.");
    expect(out).toContain("Sem prazo.");
  });
});

describe("ProgressPanel: aluno novo e prova sem data ou passada", () => {
  const empty = progress({
    total_answered: 0,
    overall_accuracy_pct: null,
    mock_pass_rate_pct: null,
    days_to_exam: null,
    readiness: "inicial",
    by_domain: BY_DOMAIN.map((d) => ({ ...d, answered: 0, correct: 0, accuracy_pct: 0 })),
    by_topic: [],
    due_reviews_count: 0,
    due_reviews_preview: [],
    mock_history: [],
  });

  it("sem dados: zeros honestos e textos de estado vazio", () => {
    const out = text(html(empty));
    expect(out).toContain("Questões respondidas 0");
    expect(out).toContain("Acerto geral sem dados");
    expect(out).toContain("Aprovação nos simulados sem simulados completos");
    expect(out).toContain("Prontidão Inicial");
    expect(out).toContain("Sem data da prova cadastrada.");
    expect(out).toContain("Nenhuma revisão vencida.");
    expect(out).toContain("Nenhum simulado finalizado ainda.");
    expect(out).toContain("Sem dados ainda");
    expect(out.match(/sem respostas/g)).toHaveLength(4);
  });

  it("prova passada", () => {
    const passed = progress({ days_to_exam: null, exam_date_passed: true });
    expect(text(html(passed))).toContain("A prova já passou.");
  });

  it("prova hoje e amanhã", () => {
    expect(text(html(progress({ days_to_exam: 0 })))).toContain("A prova é hoje.");
    expect(text(html(progress({ days_to_exam: 1 })))).toContain("Falta 1 dia para a prova.");
  });

  it("uma revisão no singular", () => {
    expect(text(html(progress({ due_reviews_count: 1, due_reviews_preview: [] })))).toContain("1 revisão vencida.");
  });
});

describe("ProgressPanel: segurança", () => {
  it("texto vindo do servidor é escapado", () => {
    const evil = "<img src=x onerror=1><script>1</script>";
    const out = html(progress({ by_domain: [DOMAIN("d", evil, 1, 1, 100)], mock_history: [{ ...FULL, estimate_warning: evil }] }));
    expect(out).not.toContain("<img");
    expect(out).not.toContain("<script");
  });

  it("nunca mostra gabarito nem identificador de questão", () => {
    expect(html(progress())).not.toMatch(/correct_keys|explanation|why_wrong|question_id|q-secreto/);
  });

  it("estado desconhecido de prontidão ou faixa não quebra a renderização", () => {
    const odd = progress({ readiness: "x" as never, mock_history: [{ ...FULL, by_domain: [{ ...FULL.by_domain[0]!, band: "y" as never }] }] });
    expect(() => html(odd)).not.toThrow();
  });
});
