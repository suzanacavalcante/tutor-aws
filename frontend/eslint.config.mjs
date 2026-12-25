import jsxA11y from "eslint-plugin-jsx-a11y";
import nextPlugin from "@next/eslint-plugin-next";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

// Sem `eslint-config-next`: os plugins de React que ele traz não aceitam o ESLint 10.
// Regra de dependência entre camadas (D-24, D-38, estilo arquitetural seção 6): as dependências
// apontam para dentro. `lib/` é o `domain`; `application/` só enxerga `lib/`; `infrastructure/` e a
// interface (`components/`, `app/`) enxergam `application/` e `lib/`, nunca um ao outro. Só as raízes
// de composição ligam `infrastructure/`: `app/api/**/route.ts` e os contêineres `ChatApp`/`LoginApp`
// (ADR-0019). O teste `tests/architecture-lint.test.ts` prova que um import proibido derruba o lint.
export default tseslint.config(
  { ignores: [".next/**", "next-env.d.ts"] },
  ...tseslint.configs.recommended,
  nextPlugin.configs["core-web-vitals"],
  reactHooks.configs.flat.recommended,
  jsxA11y.flatConfigs.strict,
  {
    // o log de mensagens e o painel lateral rolam: precisam de foco para quem navega pelo teclado
    rules: { "jsx-a11y/no-noninteractive-tabindex": ["error", { roles: ["log", "region"], tags: [] }] },
  },
  ...layerRules(),
);

/** `no-restricted-imports` por camada. Padrões `@/...` e relativos (`../`) valem juntos. */
function layerRules() {
  const ui = ["react", "react-dom", "next"];
  const uiSub = ["react/**", "react-dom/**", "next/**"];
  // com e sem subcaminho: `@/infrastructure` (um `index`) também é a camada
  const toUi = ["@/components", "@/components/**", "@/app", "@/app/**", "**/components", "**/components/**", "**/app", "**/app/**"];
  const toInfra = ["@/infrastructure", "@/infrastructure/**", "**/infrastructure", "**/infrastructure/**"];
  const toApplication = ["@/application", "@/application/**", "**/application", "**/application/**"];
  // `no-restricted-imports` não olha `import()`; o seletor abaixo cobre o import dinâmico. Os
  // padrões usam `.` no lugar da barra (o esquery não aceita `/` dentro de uma regex).
  const dynamic = (layers, message) => ({
    selector: `ImportExpression[source.value=/^(@|[.]+).(${layers.join("|")})|^(${layers.filter((l) => /^(react|react-dom|next)$/.test(l)).join("|") || "$^"})($|.)/]`,
    message,
  });
  const rule = (paths, patterns, message, dynamicLayers = []) => ({
    "no-restricted-imports": ["error", { paths: paths.map((name) => ({ name, message })), patterns: patterns.map((group) => ({ group: [group], message })) }],
    "no-restricted-syntax": ["error", dynamic(dynamicLayers, message)],
  });
  return [
    {
      // 1. domain: sem framework, sem as camadas de fora
      files: ["lib/**/*.ts"],
      rules: rule(ui, [...uiSub, ...toUi, ...toInfra, ...toApplication], "`lib/` (domain) não importa framework nem outras camadas (D-24, regra 1).", ["infrastructure", "application", "components", "app", "react", "react-dom", "next"]),
    },
    {
      // 2. application: só domain; sem framework, infraestrutura nem interface
      files: ["application/**/*.ts"],
      rules: rule(ui, [...uiSub, ...toUi, ...toInfra], "`application/` só importa `lib/` (D-24, regra 2).", ["infrastructure", "components", "app", "react", "react-dom", "next"]),
    },
    {
      // 3. infrastructure: não importa a interface
      files: ["infrastructure/**/*.ts"],
      rules: rule(["react", "react-dom"], ["react-dom/**", ...toUi], "`infrastructure/` não importa a interface (D-24, regra 3).", ["components", "app", "react", "react-dom"]),
    },
    {
      // 3. interface: não importa infrastructure, salvo nas raízes de composição abaixo
      files: ["components/**/*.{ts,tsx}", "app/**/*.{ts,tsx}"],
      ignores: ["components/ChatApp.tsx", "components/LoginApp.tsx", "app/api/**/route.ts"],
      rules: rule([], toInfra, "A interface só liga `infrastructure/` nas raízes de composição (D-24, regra 3; ADR-0019).", ["infrastructure"]),
    },
  ];
}
