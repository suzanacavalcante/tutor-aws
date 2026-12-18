/** O que o proxy sabe de uma chamada à agent-api. Tipo puro, sem rede. */
export type AgentApiResult =
  | { kind: "response"; status: number; body: unknown }
  | { kind: "timeout" }
  | { kind: "unavailable" }
  | { kind: "misconfigured" };
