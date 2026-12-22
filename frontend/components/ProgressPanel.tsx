// Painel do aluno (#41): mostra o progresso que a study-api calculou. Nada é recalculado aqui,
// exceto a formatação (`lib/progress-format`) e o tempo restante do simulado, que sai de
// `deadline_at` e `server_time` do próprio progresso, nunca do relógio do navegador (D-07, D-49).
// Todo texto entra como filho de React (escapado). O progresso não traz gabarito nem texto de
// questão; a prévia da fila só tem tópico e domínio.

import type { ReactNode } from "react";

import {
  barWidth,
  BAND_LABEL,
  countdownText,
  formatAvgTime,
  formatDate,
  formatPct,
  formatRemaining,
  plural,
  READINESS_LABEL,
  remainingSeconds,
} from "@/lib/progress-format";
import { planStateOf, type ProgressState } from "@/lib/progress-state";
import type { MockExamHistoryItem, Progress } from "@/lib/types";

import { StudyPlanView } from "./StudyPlanView";

export interface PanelSlot {
  id: string;
  title: string;
  content: ReactNode;
}

export function ProgressPanel({ state, onRetry }: { state: ProgressState; onRetry?: () => void }) {
  return (
    <div className="panel">
      <h2 className="panel-title">Seu progresso</h2>
      {state.status === "loading" && (
        <p className="slot-empty" role="status">
          Carregando seu progresso...
        </p>
      )}
      {state.status === "error" && (
        <div className="plan-error" role="alert">
          <p>{state.message}</p>
          {onRetry && (
            <button type="button" className="ghost" onClick={onRetry}>
              Tentar de novo
            </button>
          )}
        </div>
      )}
      {state.status === "ready" && (
        <ul className="slots">
          {panelSlots(state, onRetry).map((slot) => (
            <li key={slot.id} className="slot">
              <h3>{slot.title}</h3>
              {slot.content}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Os blocos do painel, na ordem de leitura (o cronograma, o mais longo, por último). O simulado em andamento só aparece quando existe. */
export function panelSlots(state: ProgressState & { status: "ready" }, onRetry?: () => void): PanelSlot[] {
  const { progress } = state;
  const slots: PanelSlot[] = [
    { id: "exam", title: "Dias até a prova", content: <p className="countdown">{countdownText(progress.days_to_exam, progress.exam_date_passed)}</p> },
    { id: "totals", title: "Questões e acerto", content: <Totals progress={progress} /> },
    { id: "domains", title: "Acerto por domínio", content: <Domains progress={progress} /> },
    { id: "reviews", title: "Revisões", content: <Reviews progress={progress} /> },
  ];
  if (progress.active_mock_exam) {
    slots.push({ id: "mock", title: "Simulado em andamento", content: <ActiveMock progress={progress} /> });
  }
  slots.push(
    { id: "history", title: "Histórico de simulados", content: <History progress={progress} /> },
    { id: "times", title: "Tempo médio por questão", content: <Times progress={progress} /> },
    { id: "schedule", title: "Cronograma de estudo", content: <StudyPlanView state={planStateOf(state)} onRetry={onRetry} /> },
  );
  return slots;
}

function Totals({ progress }: { progress: Progress }) {
  const passRate =
    progress.mock_pass_rate_pct === null ? "sem simulados completos" : formatPct(progress.mock_pass_rate_pct);
  return (
    <dl className="stats">
      <Stat label="Questões respondidas" value={String(progress.total_answered)} />
      <Stat label="Acerto geral" value={formatPct(progress.overall_accuracy_pct)} />
      <Stat label="Aprovação nos simulados" value={passRate} />
      <Stat label="Prontidão" value={READINESS_LABEL[progress.readiness] ?? progress.readiness} />
    </dl>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Domains({ progress }: { progress: Progress }) {
  return (
    <>
      <ul className="domains">
        {progress.by_domain.map((domain) => (
          <li key={domain.domain} className="domain">
            <span className="domain-name">{domain.name_pt}</span>
            <span className="domain-value">
              {domain.answered === 0
                ? "sem respostas"
                : `${formatPct(domain.accuracy_pct)} (${domain.correct} de ${domain.answered})`}
            </span>
            <span className="bar" aria-hidden="true">
              <span className="bar-fill" style={{ width: `${barWidth(domain.answered === 0 ? null : domain.accuracy_pct)}%` }} />
            </span>
          </li>
        ))}
      </ul>
      <p className="slot-empty">Só questões pontuadas contam aqui.</p>
    </>
  );
}

function Reviews({ progress }: { progress: Progress }) {
  const count = progress.due_reviews_count;
  const names = new Map(progress.by_topic.map((topic) => [topic.topic, topic.name_pt]));
  const topics = [...new Set(progress.due_reviews_preview.map((item) => item.topic))];
  return (
    <>
      <p className="slot-text">
        {count === 0
          ? "Nenhuma revisão vencida."
          : `${count} ${plural(count, "revisão vencida", "revisões vencidas")}.`}
      </p>
      {topics.length > 0 && (
        <>
          <p className="slot-empty">
            Próximos tópicos{count > progress.due_reviews_preview.length ? " (mostrando os primeiros da fila)" : ""}:
          </p>
          <ul className="plain-list">
            {topics.map((topic) => (
              <li key={topic}>{names.get(topic) ?? "Tópico do exame"}</li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function ActiveMock({ progress }: { progress: Progress }) {
  const exam = progress.active_mock_exam;
  if (!exam) return null;
  const domainName = progress.by_domain.find((d) => d.domain === exam.domain)?.name_pt;
  const kind = exam.kind === "full" ? "Simulado completo" : `Simulado por domínio${domainName ? `: ${domainName}` : ""}`;
  const seconds = remainingSeconds(exam.deadline_at, progress.server_time);
  let time: string;
  if (exam.kind !== "full" || seconds === null) time = "Sem prazo.";
  else if (seconds === 0) time = "O prazo acabou; o simulado é enviado automaticamente.";
  else time = `Tempo restante: ${formatRemaining(seconds)} (na última atualização).`;
  return (
    <>
      <p className="slot-text">{kind} em andamento.</p>
      <p className="slot-text">{time}</p>
    </>
  );
}

function History({ progress }: { progress: Progress }) {
  if (progress.mock_history.length === 0) return <p className="slot-empty">Nenhum simulado finalizado ainda.</p>;
  return (
    <ul className="history">
      {progress.mock_history.map((exam) => (
        <HistoryItem key={exam.id} exam={exam} />
      ))}
    </ul>
  );
}

function HistoryItem({ exam }: { exam: MockExamHistoryItem }) {
  const full = exam.kind === "full";
  return (
    <li className="history-item">
      <p className="history-head">
        <span>{formatDate(exam.finished_at)}</span> · <strong>{full ? "Completo" : "Por domínio"}</strong> · acerto{" "}
        {formatPct(exam.score_pct)}
      </p>
      {full && exam.estimated_scaled_score !== null && (
        <p className="slot-text">
          Nota estimada: {exam.estimated_scaled_score} de 1000
          {exam.passed === null ? "" : exam.passed ? " · Aprovado" : " · Não aprovado"}
        </p>
      )}
      {exam.estimate_warning && <p className="slot-empty">{exam.estimate_warning}</p>}
      {full && exam.repeated_scored_count !== null && (
        <p className="slot-empty">
          {exam.repeated_scored_count} {plural(exam.repeated_scored_count, "questão repetida", "questões repetidas")}
          {exam.repeated_warning ? `: ${exam.repeated_warning}` : ""}
        </p>
      )}
      <ul className="plain-list bands">
        {exam.by_domain.map((domain) => (
          <li key={domain.domain}>
            {domain.name_pt}: <strong>{BAND_LABEL[domain.band] ?? domain.band}</strong> ({formatPct(domain.accuracy_pct)}
            {domain.low_sample_warning ? ", poucas questões" : ""})
          </li>
        ))}
      </ul>
    </li>
  );
}

function Times({ progress }: { progress: Progress }) {
  const rows = progress.by_topic.filter((topic) => topic.avg_response_time_seconds !== null);
  if (rows.length === 0) return <p className="slot-empty">Sem dados ainda: o tempo só conta no estudo avulso.</p>;
  return (
    <ul className="plain-list times">
      {rows.map((topic) => (
        <li key={topic.topic}>
          {topic.name_pt}: {formatAvgTime(topic.avg_response_time_seconds)}
        </li>
      ))}
    </ul>
  );
}
