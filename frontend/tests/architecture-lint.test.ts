// Prova que a regra de dependência (D-24) está ligada: um import proibido faz o lint falhar e os
// imports permitidos passam. Usa o ESLint de verdade, com o `eslint.config.mjs` do projeto.

import { ESLint } from "eslint";
import { describe, expect, it } from "vitest";

const eslint = new ESLint();

async function violations(filePath: string, code: string): Promise<string[]> {
  const [result] = await eslint.lintText(code, { filePath });
  return (result?.messages ?? []).filter((m) => (m.ruleId === "no-restricted-imports" || m.ruleId === "no-restricted-syntax")).map((m) => m.message);
}

const FORBIDDEN: [string, string, string][] = [
  // lib/ (domain): sem framework nem outras camadas
  ["lib/x.ts", 'import { useState } from "react";', "react"],
  ["lib/x.ts", 'import { createRoot } from "react-dom/client";', "react-dom"],
  ["lib/x.ts", 'import { NextResponse } from "next/server";', "next"],
  ["lib/x.ts", 'import type { NextConfig } from "next";', "next (tipo)"],
  ["lib/x.ts", 'import { callAgentApi } from "@/infrastructure/agent-api";', "infrastructure"],
  ["lib/x.ts", 'import { callAgentApi } from "../infrastructure/agent-api";', "infrastructure relativo"],
  ["lib/x.ts", 'import { sendMessage } from "@/application/send-message";', "application"],
  ["lib/x.ts", 'import { ChatView } from "@/components/ChatView";', "components"],
  // application/: só lib/
  ["application/x.ts", 'import { sendChat } from "@/infrastructure/chat-client";', "infrastructure"],
  ["application/x.ts", 'import { sendChat } from "../infrastructure/chat-client";', "infrastructure relativo"],
  ["application/x.ts", 'import { useState } from "react";', "react"],
  ["application/x.ts", 'import { useRouter } from "next/navigation";', "next"],
  ["application/x.ts", 'import { ChatView } from "@/components/ChatView";', "components"],
  // infrastructure/: não importa a interface
  ["infrastructure/x.ts", 'import { ChatView } from "@/components/ChatView";', "components"],
  ["infrastructure/x.ts", 'import { useState } from "react";', "react"],
  // interface: infrastructure só nas raízes de composição
  ["components/ChatView.tsx", 'import { sendChat } from "@/infrastructure/chat-client";', "view"],
  ["components/ProgressPanel.tsx", 'import { fetchProgress } from "@/infrastructure/progress-client";', "painel"],
  ["app/page.tsx", 'import { fetchProgress } from "@/infrastructure/progress-client";', "página"],
  ["app/api/_shared/http.ts", 'import { callAgentApi } from "@/infrastructure/agent-api";', "helper de rota"],
  // import dinâmico e import sem subcaminho (um `index`)
  ["components/ChatView.tsx", 'const m = import("@/infrastructure/chat-client");', "dinâmico: view"],
  ["lib/x.ts", 'const m = import("@/infrastructure/chat-client");', "dinâmico: lib"],
  ["lib/x.ts", 'const m = import("react");', "dinâmico: react em lib"],
  ["application/x.ts", 'const m = import("../infrastructure/chat-client");', "dinâmico relativo: application"],
  ["infrastructure/x.ts", 'const m = import("@/components/ChatView");', "dinâmico: infrastructure para interface"],
  ["lib/x.ts", 'import { a } from "@/infrastructure";', "sem subcaminho: @/infrastructure"],
  ["application/x.ts", 'import { a } from "../infrastructure";', "sem subcaminho: ../infrastructure"],
  ["components/ChatView.tsx", 'import { a } from "@/infrastructure";', "sem subcaminho: view"],
  ["lib/x.ts", 'import { a } from "@/application";', "sem subcaminho: application"],
  // variantes do import dinâmico: profundidade, `..` no meio, template literal e argumento não literal
  ["components/ChatView.tsx", 'const m = import("../../infrastructure/chat-client");', "dinâmico dois níveis acima"],
  ["lib/x.ts", 'const m = import("../../../infrastructure/chat-client");', "dinâmico três níveis acima"],
  ["lib/x.ts", 'const m = import("./../infrastructure/chat-client");', "dinâmico ./../"],
  ["lib/x.ts", 'const m = import("@/lib/../infrastructure/chat-client");', "dinâmico com .. depois do alias"],
  ["application/x.ts", 'const m = import("./../../infrastructure");', "dinâmico sem subcaminho, dois níveis"],
  ["application/x.ts", 'const m = import("../components/ChatView");', "dinâmico application para components"],
  ["lib/x.ts", 'const m = import("react-dom");', "dinâmico react-dom"],
  ["lib/x.ts", 'const m = import("next/navigation");', "dinâmico next/navigation"],
  ["lib/x.ts", "const m = import(`@/infrastructure/chat-client`);", "dinâmico em template literal"],
  ["lib/x.ts", "const name = 'chat-client';\nconst m = import(`@/lib/${name}`);", "template literal com expressão"],
  ["application/x.ts", "declare const path: string;\nconst m = import(path);", "argumento variável"],
  ["infrastructure/x.ts", 'const m = import("a" + "b");', "argumento por concatenação"],
  ["components/ChatView.tsx", "declare const path: string;\nconst m = import(path);", "argumento variável na view"],
  ["infrastructure/x.ts", 'const m = import("../../components/ChatView");', "dinâmico dois níveis: infrastructure para interface"],
  ["lib/x.ts", 'const m = import("@/application/send-message");', "dinâmico: lib para application"],
];

const ALLOWED: [string, string, string][] = [
  ["lib/x.ts", 'import type { Progress } from "./types";', "lib para lib"],
  ["lib/x.ts", 'import { isRecord } from "@/lib/validation";', "lib para lib (alias)"],
  ["application/x.ts", 'import { parseUserId } from "@/lib/validation";', "application para lib"],
  ["application/x.ts", 'import type { ChatClientResult } from "@/lib/client-results";', "application para lib (tipo)"],
  ["infrastructure/x.ts", 'import { parseChatResponse } from "@/lib/responses";', "infrastructure para lib"],
  ["infrastructure/x.ts", 'import "server-only";', "server-only"],
  ["components/ChatView.tsx", 'import { SUGGESTIONS } from "@/lib/suggestions";', "view para lib"],
  ["components/ChatView.tsx", 'import { useState } from "react";', "view usa react"],
  ["components/ChatApp.tsx", 'import { sendChat } from "@/infrastructure/chat-client";', "raiz: ChatApp"],
  ["components/LoginApp.tsx", 'import { checkUser } from "@/infrastructure/user-check";', "raiz: LoginApp"],
  ["components/ChatApp.tsx", 'import { sendMessage } from "@/application/send-message";', "contêiner para application"],
  ["app/api/chat/route.ts", 'import { callAgentApi } from "@/infrastructure/agent-api";', "raiz: route.ts"],
  ["app/page.tsx", 'import { ChatApp } from "@/components/ChatApp";', "página para componente"],
  ["components/ChatApp.tsx", 'const m = import("@/infrastructure/chat-client");', "dinâmico na raiz de composição"],
  ["components/ChatView.tsx", 'const m = import("@/lib/suggestions");', "dinâmico para lib"],
  ["lib/x.ts", 'const m = import("./types");', "dinâmico lib para lib"],
  ["lib/x.ts", 'import { a } from "./application-helper";', "nome parecido, outra pasta"],
  ["lib/x.ts", 'const m = import("./application-helper");', "dinâmico: nome parecido, não é a camada"],
  ["lib/x.ts", 'const m = import("./webapp");', "dinâmico: ./webapp contém \"app\" mas não é a camada"],
  ["lib/x.ts", 'const m = import("./types");', "dinâmico literal para lib"],
  ["application/x.ts", 'const m = import("@/lib/../lib/validation");', "dinâmico com .. que continua em lib"],
  ["components/ChatView.tsx", 'const m = import("../lib/suggestions");', "dinâmico relativo para lib"],
  ["components/ChatApp.tsx", 'const m = import("../../infrastructure/chat-client");', "raiz de composição: dois níveis"],
  ["components/LoginApp.tsx", 'const m = import("@/infrastructure/user-check");', "raiz de composição: LoginApp"],
  ["app/api/chat/route.ts", 'const m = import("@/infrastructure/agent-api");', "raiz de composição: route.ts"],
  ["app/api/chat/route.ts", "declare const path: string;\nconst m = import(path);", "raiz de composição: argumento variável (sem restrição de sintaxe)"],
];

describe("regra de dependência entre camadas (no-restricted-imports)", () => {
  it.each(FORBIDDEN)("%s com `%s` falha o lint (%s)", async (file, code) => {
    expect((await violations(file, code + "\nexport {};\n")).length).toBeGreaterThan(0);
  });

  it.each(ALLOWED)("%s com `%s` passa (%s)", async (file, code) => {
    expect(await violations(file, code + "\nexport {};\n")).toEqual([]);
  });

  it("a mensagem aponta a regra violada", async () => {
    const [message] = await violations("application/x.ts", 'import { a } from "@/infrastructure/b";\nexport { a };\n');
    expect(message).toMatch(/regra 2/);
  });
});
