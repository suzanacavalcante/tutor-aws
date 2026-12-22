// Cronograma no painel lateral, sem estado próprio. O plano vem calculado pela study-api: aqui só
// se exibe. Estado do tópico sempre em texto (A estudar, Revisar, Visto), nunca só por cor.
// Todo texto entra como filho de React (escapado).

import { periodTitle, reasonText, STATUS_LABEL, type PlanState } from "@/lib/study-plan";
import type { PlanItem } from "@/lib/types";

export function StudyPlanView({ state, onRetry }: { state: PlanState; onRetry?: () => void }) {
  switch (state.status) {
    case "loading":
      return (
        <p className="slot-empty" role="status">
          Carregando o cronograma...
        </p>
      );
    case "error":
      return (
        <div className="plan-error" role="alert">
          <p>{state.message}</p>
          {onRetry && (
            <button type="button" className="ghost" onClick={onRetry}>
              Tentar de novo
            </button>
          )}
        </div>
      );
    case "unavailable":
      return <p className="slot-empty">O cronograma não está disponível no momento.</p>;
    case "ready":
      break;
  }

  const { plan } = state;
  const { summary } = plan;
  return (
    <div className="plan">
      <p className="plan-summary">
        <strong>{summary.seen}</strong> de {summary.total} tópicos vistos · <strong>{summary.to_review}</strong> para
        revisar · <strong>{summary.to_study}</strong> a estudar
      </p>
      {plan.notice && <p className="plan-notice">{plan.notice}</p>}

      {plan.periods.map((period) => (
        <section key={`${period.kind}-${period.index}`} className="plan-period">
          <h4>{periodTitle(period.kind, period.index)}</h4>
          <ul className="plan-items">
            {period.items.map((item) => (
              <PlanRow key={item.topic} item={item} />
            ))}
          </ul>
        </section>
      ))}

      {plan.unscheduled.length > 0 && (
        <section className="plan-period">
          <h4>Não cabe no prazo ({plan.unscheduled.length})</h4>
          <ul className="plan-items">
            {plan.unscheduled.map((item) => (
              <PlanRow key={item.topic} item={item} />
            ))}
          </ul>
        </section>
      )}

      {plan.covered.length > 0 && (
        <details className="plan-covered">
          <summary>Já visto ({plan.covered.length})</summary>
          <ul className="plan-items">
            {plan.covered.map((item) => (
              <PlanRow key={item.topic} item={item} />
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function PlanRow({ item }: { item: PlanItem }) {
  return (
    <li className={`plan-item plan-${item.status}`}>
      <span className="plan-status">{STATUS_LABEL[item.status]}</span>
      <span className="plan-name">{item.name_pt}</span>
      <span className="plan-reason">{reasonText(item)}</span>
    </li>
  );
}
