import jsxA11y from "eslint-plugin-jsx-a11y";
import nextPlugin from "@next/eslint-plugin-next";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

// Sem `eslint-config-next`: os plugins de React que ele traz não aceitam o ESLint 10.
// A regra de dependência entre camadas (`no-restricted-imports`) é da #42 (D-24).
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
);
