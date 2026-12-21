import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as route from "@/app/api/progress/route";

import { jsonResponse, mockFetch, PROGRESS } from "./helpers";

function progressRequest(query: string): Request {
  return new Request(`http://localhost:3000/api/progress${query}`);
}

beforeEach(() => {
  vi.stubEnv("AGENT_API_URL", "http://agent-api.interna:8000/");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("GET /api/progress", () => {
  it("consulta a agent-api com o user_id codificado e repassa os campos do progresso", async () => {
    const fetchMock = mockFetch(async () => jsonResponse(200, { ...PROGRESS, segredo: "x" }));

    const response = await route.GET(progressRequest("?user_id=a%20b%3Fc"));

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual(PROGRESS);
    expect(response.headers.get("cache-control")).toBe("no-store");
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://agent-api.interna:8000/progress/a%20b%3Fc");
    expect(init.method).toBe("GET");
  });

  it.each(["", "?user_id=", "?user_id=..", "?user_id=a%2Fb", "?user_id=a&user_id=b"])(
    "recusa com 422 sem chamar a agent-api: %s",
    async (query) => {
      const fetchMock = mockFetch(async () => jsonResponse(200, PROGRESS));

      const response = await route.GET(progressRequest(query));

      expect(response.status).toBe(422);
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it.each([404, 422, 503])("repassa o status %i", async (status) => {
    mockFetch(async () => jsonResponse(status, { detail: "Aluno não encontrado." }));

    const response = await route.GET(progressRequest("?user_id=x"));

    expect(response.status).toBe(status);
    expect(await response.json()).toEqual({ detail: "Aluno não encontrado." });
  });

  it.each([
    ["sem mock_history", { ...PROGRESS, mock_history: undefined }],
    ["sem server_time", { ...PROGRESS, server_time: undefined }],
    ["payload de erro com 200", { error: "unavailable" }],
  ])("200 fora do contrato vira 502: %s", async (_nome, body) => {
    mockFetch(async () => jsonResponse(200, body));

    const response = await route.GET(progressRequest("?user_id=x"));

    expect(response.status).toBe(502);
  });

  it("estouro do prazo vira 504", async () => {
    vi.stubEnv("AGENT_API_PROGRESS_TIMEOUT_MS", "20");
    mockFetch(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init.signal!.addEventListener("abort", () => reject(init.signal!.reason));
        }),
    );

    const response = await route.GET(progressRequest("?user_id=x"));

    expect(response.status).toBe(504);
  });

  it("não devolve cabeçalhos de CORS, nem os da agent-api", async () => {
    mockFetch(async () => jsonResponse(200, PROGRESS, { "access-control-allow-origin": "*" }));

    const response = await route.GET(progressRequest("?user_id=x"));

    expect([...response.headers.keys()].filter((name) => name.startsWith("access-control-"))).toEqual([]);
  });

  it("só expõe GET", () => {
    expect(Object.keys(route).filter((name) => /^[A-Z]+$/.test(name))).toEqual(["GET"]);
  });
});

describe("GET /api/progress com o cronograma (#133)", () => {
  it("repassa o study_plan ao navegador e aceita a resposta sem ele", async () => {
    const plan = { mode: "sem_data", summary: { total: 19 } };
    mockFetch(async () => jsonResponse(200, { ...PROGRESS, study_plan: plan }));
    const withPlan = await route.GET(new Request("http://localhost/api/progress?user_id=aluno-1"));
    expect((await withPlan.json()).study_plan).toEqual(plan);

    mockFetch(async () => jsonResponse(200, PROGRESS));
    const without = await route.GET(new Request("http://localhost/api/progress?user_id=aluno-1"));
    expect(without.status).toBe(200);
    expect("study_plan" in (await without.json())).toBe(false);
  });

  it("study_plan que não é objeto vira 502", async () => {
    mockFetch(async () => jsonResponse(200, { ...PROGRESS, study_plan: "x" }));
    const response = await route.GET(new Request("http://localhost/api/progress?user_id=aluno-1"));
    expect(response.status).toBe(502);
  });
});
