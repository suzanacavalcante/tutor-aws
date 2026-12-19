// Painel do aluno: estrutura e espaços reservados. O conteúdo real (acerto por domínio, total e
// sequência, dias até a prova) é da #41 e o cronograma da #133; até lá cada bloco diz, sem fingir
// dados, que ainda não está disponível (princípio "honestidade sobre o que ainda não existe").

import type { ReactNode } from "react";

export interface PanelSlot {
  id: string;
  title: string;
  /** Conteúdo real do bloco; sem ele aparece o estado vazio. */
  content?: ReactNode;
  empty: string;
}

export const PANEL_SLOTS: readonly PanelSlot[] = [
  { id: "domains", title: "Acerto por domínio", empty: "Ainda não aparece aqui. Pergunte ao tutor como você está indo." },
  { id: "totals", title: "Questões e sequência", empty: "Ainda não aparece aqui." },
  { id: "exam", title: "Dias até a prova", empty: "Ainda não aparece aqui." },
  { id: "schedule", title: "Cronograma de estudo", empty: "Em breve: o que estudar e o que você já viu." },
];

export function ProgressPanel({ slots = PANEL_SLOTS }: { slots?: readonly PanelSlot[] }) {
  return (
    <div className="panel">
      <h2 className="panel-title">Seu progresso</h2>
      <ul className="slots">
        {slots.map((slot) => (
          <li key={slot.id} className="slot">
            <h3>{slot.title}</h3>
            {slot.content ?? <p className="slot-empty">{slot.empty}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}
