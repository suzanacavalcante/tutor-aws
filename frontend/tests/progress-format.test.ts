import { describe, expect, it } from "vitest";

import {
  barWidth,
  countdownText,
  formatAvgTime,
  formatDate,
  formatPct,
  formatRemaining,
  plural,
  remainingSeconds,
} from "@/lib/progress-format";

describe("formatPct", () => {
  it.each([
    [0, "0%"],
    [100, "100%"],
    [73.3, "73,3%"],
    [73.25, "73,3%"],
    [66.666, "66,7%"],
    [50, "50%"],
  ])("%s -> %s", (value, text) => expect(formatPct(value)).toBe(text));

  it("sem dados", () => {
    expect(formatPct(null)).toBe("sem dados");
    expect(formatPct(Number.NaN)).toBe("sem dados");
  });
});

describe("barWidth", () => {
  it.each([
    [null, 0],
    [Number.NaN, 0],
    [-5, 0],
    [0, 0],
    [42.5, 42.5],
    [100, 100],
    [130, 100],
  ])("%s -> %s", (value, width) => expect(barWidth(value)).toBe(width));
});

describe("countdownText", () => {
  it.each([
    [null, false, "Sem data da prova cadastrada. Informe a data ao tutor."],
    [null, true, "A prova já passou. Informe uma nova data ao tutor."],
    [5, true, "A prova já passou. Informe uma nova data ao tutor."],
    [0, false, "A prova é hoje."],
    [1, false, "Falta 1 dia para a prova."],
    [2, false, "Faltam 2 dias para a prova."],
    [120, false, "Faltam 120 dias para a prova."],
  ])("%s dias, passou=%s", (days, passed, text) => expect(countdownText(days, passed)).toBe(text));
});

describe("remainingSeconds (referência: server_time, não o relógio do navegador)", () => {
  const server = "2026-12-22T15:00:00Z";

  it("diferença entre deadline_at e server_time", () => {
    expect(remainingSeconds("2026-12-22T16:30:00Z", server)).toBe(5400);
    expect(remainingSeconds("2026-12-22T15:00:01Z", server)).toBe(1);
  });

  it("trunca os milissegundos", () => {
    expect(remainingSeconds("2026-12-22T15:00:01.900Z", server)).toBe(1);
  });

  it("prazo vencido não fica negativo", () => {
    expect(remainingSeconds("2026-12-22T14:59:00Z", server)).toBe(0);
    expect(remainingSeconds(server, server)).toBe(0);
  });

  it("sem prazo ou data inválida", () => {
    expect(remainingSeconds(null, server)).toBeNull();
    expect(remainingSeconds("x", server)).toBeNull();
    expect(remainingSeconds("2026-12-22T16:00:00Z", "x")).toBeNull();
  });

  it("ignora o relógio do navegador", () => {
    const real = Date.now;
    Date.now = () => Date.parse("2030-01-01T00:00:00Z");
    try {
      expect(remainingSeconds("2026-12-22T16:00:00Z", server)).toBe(3600);
    } finally {
      Date.now = real;
    }
  });
});

describe("formatRemaining", () => {
  it.each([
    [0, "menos de 1 min"],
    [59, "menos de 1 min"],
    [60, "1 min"],
    [2520, "42 min"],
    [3599, "59 min"],
    [3600, "1 h 00 min"],
    [3900, "1 h 05 min"],
    [5400, "1 h 30 min"],
  ])("%s s -> %s", (seconds, text) => expect(formatRemaining(seconds)).toBe(text));
});

describe("formatAvgTime", () => {
  it.each([
    [0, "0 s"],
    [44.6, "45 s"],
    [59.4, "59 s"],
    [60, "1 min 00 s"],
    [80, "1 min 20 s"],
    [125.4, "2 min 05 s"],
  ])("%s -> %s", (seconds, text) => expect(formatAvgTime(seconds)).toBe(text));

  it("sem dados", () => {
    expect(formatAvgTime(null)).toBe("sem dados");
    expect(formatAvgTime(-1)).toBe("sem dados");
  });
});

describe("formatDate", () => {
  it("usa o fuso de Brasília", () => {
    expect(formatDate("2026-12-22T02:00:00Z")).toBe("21/12/2026"); // 23h do dia 21 em Brasília
    expect(formatDate("2026-12-22T15:00:00Z")).toBe("22/12/2026");
  });

  it("data inválida vira vazio", () => {
    expect(formatDate("x")).toBe("");
  });
});

describe("plural", () => {
  it("singular só no 1", () => {
    expect(plural(1, "questão", "questões")).toBe("questão");
    expect(plural(0, "questão", "questões")).toBe("questões");
    expect(plural(2, "questão", "questões")).toBe("questões");
  });
});
