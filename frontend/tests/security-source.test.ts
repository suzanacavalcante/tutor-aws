// Varredura do código-fonte: o que a revisão de segurança (#42) exige que nunca apareça.

import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const ROOT = join(import.meta.dirname, "..");
const SOURCE_DIRS = ["app", "components", "lib", "application", "infrastructure"];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : /\.(ts|tsx)$/.test(name) ? [path] : [];
  });
}

/** Código sem comentários de linha (os comentários podem citar o que é proibido). */
function code(path: string): string {
  return readFileSync(path, "utf8")
    .split("\n")
    .filter((line) => !line.trim().startsWith("//") && !line.trim().startsWith("*"))
    .join("\n");
}

const SOURCES = SOURCE_DIRS.flatMap((dir) => files(join(ROOT, dir)));

describe("varredura do código-fonte", () => {
  it("encontrou os arquivos", () => {
    expect(SOURCES.length).toBeGreaterThan(30);
  });

  it.each([
    ["dangerouslySetInnerHTML", /dangerouslySetInnerHTML/],
    ["innerHTML / outerHTML / insertAdjacentHTML", /\b(innerHTML|outerHTML|insertAdjacentHTML)\b/],
    ["document.write", /document\.write/],
    ["eval / new Function", /\beval\(|new Function\(/],
    ["variável pública do Next (NEXT_PUBLIC_)", /NEXT_PUBLIC_/],
    ["target=_blank sem rel", /target=["']_blank["'](?![^>]*rel=)/],
    ["<img>, <iframe>, <script> e <a> no JSX", /<(img|iframe|script|a)[\s>]/],
  ])("sem %s", (_name, pattern) => {
    const offenders = SOURCES.filter((path) => pattern.test(code(path))).map((path) => path.slice(ROOT.length));
    expect(offenders).toEqual([]);
  });

  it("a URL da agent-api só é lida em código de servidor (server-only)", () => {
    const readers = SOURCES.filter((path) => code(path).includes("AGENT_API_URL"));
    expect(readers.map((p) => p.slice(ROOT.length + 1).replaceAll("\\", "/"))).toEqual(["infrastructure/agent-api.ts"]);
    expect(readFileSync(readers[0]!, "utf8")).toContain('import "server-only"');
  });

  it("os arquivos de servidor importam server-only", () => {
    for (const file of ["infrastructure/agent-api.ts", "app/api/_shared/http.ts", "app/api/_shared/limits.ts"]) {
      expect(readFileSync(join(ROOT, file), "utf8"), file).toContain('import "server-only"');
    }
  });
});
