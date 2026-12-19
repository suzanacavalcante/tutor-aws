/** Atalhos de início de conversa: o rótulo é curto, a mensagem enviada é completa. */
export interface Suggestion {
  label: string;
  message: string;
}

export const SUGGESTIONS: readonly Suggestion[] = [
  { label: "Explique um serviço", message: "Explique um serviço da AWS que costuma cair na prova do CLF-C02." },
  { label: "Me dê uma questão", message: "Me dê uma questão para praticar." },
  { label: "Como estou indo?", message: "Como está o meu progresso até agora?" },
  { label: "O que estudar hoje?", message: "O que eu devo estudar hoje?" },
];
