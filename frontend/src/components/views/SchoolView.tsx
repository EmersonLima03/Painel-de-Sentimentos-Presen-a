import { useEffect, useState } from "react";
import { PageHeader } from "../layout/PageHeader";
import { MetricCard } from "../ui/MetricCard";
import { UnavailableState, EmptyState, LoadingState } from "../ui/EmptyState";
import { DeviceStatusCard } from "../ui/DeviceStatusCard";
import { SectionHeader } from "../ui/SectionHeader";
import { toFriendlyError } from "../../utils/friendlyError";

type Props = {
  active: boolean;
};

/**
 * Fetch de GET /dashboard/api/overview SOMENTE quando a tela está ativa.
 * Não entra no poll global de 2s. Falha silenciosa → UnavailableState.
 */
export function SchoolView({ active }: Props) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setErr("");
      try {
        const token = localStorage.getItem("api_token") || "";
        const headers: HeadersInit = token ? { "X-API-Token": token } : {};
        const r = await fetch("/dashboard/api/overview", { headers });
        if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
        const json = await r.json();
        if (!cancelled) setData(json);
      } catch (e) {
        toFriendlyError(e);
        if (!cancelled) {
          setData(null);
          setErr("overview_unavailable");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [active]);

  const cameras = data?.cameras;
  const system = data?.system;
  const observability = data?.observability;
  const session = data?.session;

  const presentCount = session?.present_count;
  const pendingReview = observability?.pending_review;
  const offlineCount =
    cameras?.total != null && cameras?.online != null
      ? Math.max(0, Number(cameras.total) - Number(cameras.online))
      : null;

  return (
    <section className="school-view">
      <PageHeader
        title="Visão da escola"
        subtitle="Resumo deste painel neste momento"
        hideDisclaimer
      />

      {loading && <LoadingState label="Carregando visão da escola…" />}

      {!loading && err && (
        <UnavailableState
          title="Resumo indisponível no momento"
          message="Não foi possível obter o resumo. As telas Ao vivo e Relatório continuam funcionando."
        />
      )}

      {!loading && !err && (
        <>
          <div className="metric-row metric-row-school">
            {presentCount != null && (
              <MetricCard
                label="Alunos presentes"
                value={presentCount}
                sub="Sessão deste painel"
                tone="primary"
              />
            )}
            {pendingReview != null && (
              <MetricCard
                label="Eventos pendentes"
                value={pendingReview}
                tone={pendingReview > 0 ? "warn" : "default"}
              />
            )}
            {offlineCount != null && (
              <MetricCard
                label="Câmeras offline"
                value={offlineCount}
                tone={offlineCount > 0 ? "warn" : "default"}
              />
            )}
            {presentCount == null && pendingReview == null && offlineCount == null && (
              <MetricCard label="Dados da escola" value="—" unavailable />
            )}
          </div>

          <div className="panel">
            <SectionHeader title="Turmas em andamento" />
            <EmptyState
              title="Nenhuma turma listada aqui ainda"
              message="Acompanhe a sessão ativa na tela Ao vivo. A lista de todas as turmas da escola chega em uma próxima versão."
            />
          </div>

          <div className="school-grid">
            <DeviceStatusCard
              online={cameras?.online}
              total={cameras?.total}
              items={cameras?.items}
            />
            <div className="panel">
              <SectionHeader title="Este painel" />
              {system?.school_id || system?.device_id ? (
                <details className="school-tech-details">
                  <summary className="muted">Identificação técnica</summary>
                  {system?.school_id && (
                    <p className="muted">
                      Escola (id): <code>{system.school_id}</code>
                    </p>
                  )}
                  {system?.device_id && (
                    <p className="muted">
                      Painel: <code>{system.device_id}</code>
                    </p>
                  )}
                </details>
              ) : (
                <p className="muted">Painel local da escola.</p>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
