import { useState } from "react";
import { PageHeader } from "../layout/PageHeader";
import { UnavailableState, EmptyState } from "../ui/EmptyState";
import { SectionHeader } from "../ui/SectionHeader";
import { collectReviewEvents, isPendingReview } from "../../utils/events";
import { eventTypePt } from "../../labels";
import { CloudHistoryPanel } from "../../cloud/CloudHistoryPanel";

type Props = {
  events: any[];
  tracks: any[];
  report: any;
};

export function HistoryView({ events, tracks, report }: Props) {
  const [period, setPeriod] = useState<"week" | "month">("week");
  const pending = collectReviewEvents(tracks, events).filter(isPendingReview);

  const byType: Record<string, number> = {};
  for (const ev of pending) {
    const t = String(ev.event_type || "outro");
    byType[t] = (byType[t] || 0) + 1;
  }

  return (
    <section className="history-view">
      <CloudHistoryPanel />

      <PageHeader
        title="Sessão de hoje"
        subtitle="Pendências da aula atual neste painel"
        hideDisclaimer
      />

      <div className="period-toggle" role="group" aria-label="Período">
        <button
          type="button"
          className={`filter-chip ${period === "week" ? "active" : ""}`}
          onClick={() => setPeriod("week")}
          aria-pressed={period === "week"}
        >
          Semanal
        </button>
        <button
          type="button"
          className={`filter-chip ${period === "month" ? "active" : ""}`}
          onClick={() => setPeriod("month")}
          aria-pressed={period === "month"}
        >
          Mensal
        </button>
      </div>

      <UnavailableState
        title="Histórico do período ainda não disponível"
        message={`Quando as aulas forem salvas, o resumo ${period === "week" ? "semanal" : "mensal"} aparece aqui. Por enquanto, use a tabela de aulas anteriores acima e o relatório da sessão atual.`}
      />

      <div className="panel">
        <SectionHeader
          title="Pendências de revisão (aula atual)"
          subtitle="Somente a sessão ativa"
        />
        {pending.length === 0 ? (
          <EmptyState
            title="Nenhuma pendência"
            message="Nenhum evento pendente de revisão na sessão atual."
          />
        ) : (
          <table className="report-table compact">
            <thead>
              <tr>
                <th>Tipo</th>
                <th>Quantidade</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(byType).map(([t, n]) => (
                <tr key={t}>
                  <td>{eventTypePt(t)}</td>
                  <td>{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {report?.events_reviewed != null && (
          <p className="muted">
            Revisados nesta sessão: {report.events_reviewed}
          </p>
        )}
      </div>
    </section>
  );
}
