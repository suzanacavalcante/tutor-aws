import { describe, expect, it } from "vitest";

import { clientKey, createRateLimiter, DEFAULT_RATE_LIMITS, readRateLimitConfig } from "@/lib/rate-limit";

function clock(start = 1_000_000) {
  let t = start;
  return { now: () => t, advance: (ms: number) => void (t += ms) };
}

describe("createRateLimiter", () => {
  it("deixa passar até o limite e barra a seguinte, com Retry-After", () => {
    const c = clock();
    const rl = createRateLimiter({ limit: 3, windowMs: 60_000, now: c.now });
    expect([1, 2, 3].map(() => rl.take("a").allowed)).toEqual([true, true, true]);
    c.advance(10_000);
    expect(rl.take("a")).toEqual({ allowed: false, retryAfterSeconds: 50 });
  });

  it("a janela zera depois do prazo", () => {
    const c = clock();
    const rl = createRateLimiter({ limit: 1, windowMs: 60_000, now: c.now });
    rl.take("a");
    expect(rl.take("a").allowed).toBe(false);
    c.advance(59_999);
    expect(rl.take("a").allowed).toBe(false);
    c.advance(1);
    expect(rl.take("a").allowed).toBe(true);
  });

  it("cada cliente tem o seu contador", () => {
    const rl = createRateLimiter({ limit: 1, windowMs: 60_000, now: clock().now });
    rl.take("a");
    expect(rl.take("a").allowed).toBe(false);
    expect(rl.take("b").allowed).toBe(true);
  });

  it("Retry-After nunca é menor que 1", () => {
    const c = clock();
    const rl = createRateLimiter({ limit: 1, windowMs: 1_000, now: c.now });
    rl.take("a");
    c.advance(999);
    expect(rl.take("a").retryAfterSeconds).toBe(1);
  });

  it("limite 0 desliga", () => {
    const rl = createRateLimiter({ limit: 0, windowMs: 60_000, now: clock().now });
    for (let i = 0; i < 100; i++) expect(rl.take("a").allowed).toBe(true);
    expect(rl.peek("a").allowed).toBe(true);
  });

  it("peek não conta e só barra quando o limite já foi atingido", () => {
    const rl = createRateLimiter({ limit: 2, windowMs: 60_000, now: clock().now });
    expect(rl.peek("a").allowed).toBe(true);
    rl.take("a");
    expect(rl.peek("a").allowed).toBe(true);
    rl.take("a");
    expect(rl.peek("a").allowed).toBe(false);
    expect(rl.peek("a").allowed).toBe(false); // consultar não gasta nada
    expect(rl.peek("b").allowed).toBe(true);
  });

  it("não guarda clientes além do teto", () => {
    const rl = createRateLimiter({ limit: 1, windowMs: 60_000, now: clock().now, maxKeys: 3 });
    for (const key of ["a", "b", "c", "d"]) rl.take(key);
    // "a" foi descartado para dar lugar a "d": volta a passar
    expect(rl.take("a").allowed).toBe(true);
    // os recentes seguem contados
    expect(rl.take("d").allowed).toBe(false);
  });

  it("descarta entradas vencidas antes de expulsar as ativas", () => {
    const c = clock();
    const rl = createRateLimiter({ limit: 1, windowMs: 1_000, now: c.now, maxKeys: 2 });
    rl.take("velho");
    c.advance(2_000);
    rl.take("b");
    rl.take("c"); // cheio: remove o vencido "velho"
    expect(rl.take("b").allowed).toBe(false);
  });
});

describe("readRateLimitConfig", () => {
  it("padrões sem variáveis", () => {
    expect(readRateLimitConfig({})).toEqual(DEFAULT_RATE_LIMITS);
    expect(DEFAULT_RATE_LIMITS).toEqual({ chatPerMinute: 30, progressPerMinute: 120, notFoundPerMinute: 10, trustProxy: false });
  });

  it("lê as variáveis", () => {
    expect(
      readRateLimitConfig({
        RATE_LIMIT_CHAT_PER_MINUTE: "5",
        RATE_LIMIT_PROGRESS_PER_MINUTE: "7",
        RATE_LIMIT_NOT_FOUND_PER_MINUTE: "2",
        RATE_LIMIT_TRUST_PROXY: " TRUE ",
      }),
    ).toEqual({ chatPerMinute: 5, progressPerMinute: 7, notFoundPerMinute: 2, trustProxy: true });
  });

  it.each(["abc", "-1", "1.5", "999999", ""])("valor inválido %j volta ao padrão", (value) => {
    expect(readRateLimitConfig({ RATE_LIMIT_CHAT_PER_MINUTE: value }).chatPerMinute).toBe(DEFAULT_RATE_LIMITS.chatPerMinute);
  });

  it("0 desliga de propósito", () => {
    expect(readRateLimitConfig({ RATE_LIMIT_CHAT_PER_MINUTE: "0" }).chatPerMinute).toBe(0);
  });

  it("trust proxy só com 'true'", () => {
    expect(readRateLimitConfig({ RATE_LIMIT_TRUST_PROXY: "1" }).trustProxy).toBe(false);
  });
});

describe("clientKey", () => {
  it("sem proxy confiável o cabeçalho é ignorado (forjável)", () => {
    expect(clientKey("9.9.9.9", false)).toBe("local");
    expect(clientKey(null, false)).toBe("local");
  });

  it("com proxy confiável usa o endereço MAIS À DIREITA, o que o proxy acrescentou", () => {
    expect(clientKey("1.2.3.4, 5.6.7.8", true)).toBe("5.6.7.8");
    expect(clientKey("9.9.9.9, 8.8.8.8, 203.0.113.7", true)).toBe("203.0.113.7");
    expect(clientKey("203.0.113.7", true)).toBe("203.0.113.7");
    // trocar só o que o cliente mandou (itens anteriores) não muda a chave
    expect(clientKey("9.9.9.1, 203.0.113.7", true)).toBe(clientKey("9.9.9.2, 203.0.113.7", true));
    expect(clientKey("2001:db8::1", true)).toBe("2001:db8::1");
  });

  it("cabeçalho ausente ou fora do formato vira 'unknown'", () => {
    expect(clientKey(null, true)).toBe("unknown");
    expect(clientKey("", true)).toBe("unknown");
    expect(clientKey("<script>", true)).toBe("unknown");
    expect(clientKey("203.0.113.7, <script>", true)).toBe("unknown");
    expect(clientKey("203.0.113.7,", true)).toBe("unknown");
    expect(clientKey("a".repeat(100), true)).toBe("unknown");
  });
});
