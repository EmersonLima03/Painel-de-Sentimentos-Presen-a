import { useEffect, useState } from "react";
import { UnavailableState, EmptyState, LoadingState } from "../components/ui/EmptyState";
import { PageHeader } from "../components/layout/PageHeader";
import { supabase, supabaseConfigured } from "./supabaseClient";

type SessionRow = {
  id: string;
  title: string | null;
  status: string;
  started_at: string;
  ended_at: string | null;
  schools?: { name: string } | null;
  class_groups?: { name: string } | null;
  subjects?: { name: string } | null;
};

/**
 * Histórico real a partir do Supabase (sessões sincronizadas).
 * Se cloud não configurado / sem login, estado honesto.
 */
export function CloudHistoryPanel() {
  const [rows, setRows] = useState<SessionRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [selected, setSelected] = useState<any>(null);

  useEffect(() => {
    if (!supabaseConfigured || !supabase) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setErr("");
      const { data: sess } = await supabase.auth.getSession();
      if (!sess.session) {
        if (!cancelled) {
          setLoading(false);
          setErr("login_required");
        }
        return;
      }
      const { data, error } = await supabase
        .from("class_sessions")
        .select(
          "id, title, status, started_at, ended_at, schools(name), class_groups(name), subjects(name)"
        )
        .order("started_at", { ascending: false })
        .limit(50);
      if (cancelled) return;
      setLoading(false);
      if (error) {
        setErr(error.message);
        return;
      }
      setRows((data as any) || []);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function openReport(sessionId: string) {
    if (!supabase) return;
    setSelected(null);
    const { data, error } = await supabase
      .from("session_report_snapshots")
      .select("report, captured_at, is_final, schema_version")
      .eq("session_id", sessionId)
      .order("captured_at", { ascending: false })
      .limit(1)
      .maybeSingle();
    if (error) {
      setErr(error.message);
      return;
    }
    if (!data) {
      setErr("snapshot_pending");
      setSelected({ pending: true, session_id: sessionId });
      return;
    }
    setSelected(data);
    setErr("");
  }

  if (!supabaseConfigured) {
    return (
      <UnavailableState
        title="Histórico de aulas ainda não configurado"
        message="Quando a conexão com a nuvem estiver ativa, as aulas anteriores aparecem aqui."
      />
    );
  }

  if (err === "login_required") {
    return (
      <UnavailableState
        title="Faça login para ver o histórico"
        message="Entre na conta em Configurações para ver as aulas anteriores."
      />
    );
  }

  if (loading) return <LoadingState label="Carregando aulas anteriores…" />;

  const statusPt = (s: string) => {
    const v = String(s || "").toLowerCase();
    if (v === "ended" || v === "closed" || v === "finished") return "Encerrada";
    if (v === "active" || v === "live" || v === "running") return "Em andamento";
    return s || "—";
  };

  return (
    <section className="cloud-history">
      <PageHeader title="Histórico" subtitle="Aulas anteriores" hideDisclaimer />
      {err && err !== "snapshot_pending" && <p className="error-text">{err}</p>}
      {rows.length === 0 ? (
        <EmptyState
          title="Nenhuma aula anterior ainda"
          message="Quando as sessões forem salvas, elas aparecem nesta lista."
        />
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Data</th>
              <th>Escola</th>
              <th>Turma</th>
              <th>Disciplina</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.started_at).toLocaleString("pt-BR")}</td>
                <td>{(r.schools as any)?.name || "—"}</td>
                <td>{(r.class_groups as any)?.name || "—"}</td>
                <td>{(r.subjects as any)?.name || "—"}</td>
                <td>
                  <span
                    className={`status-badge ${
                      String(r.status).toLowerCase() === "active" ? "good" : "muted"
                    }`}
                  >
                    {statusPt(r.status)}
                  </span>
                </td>
                <td>
                  <button type="button" className="btn-link" onClick={() => void openReport(r.id)}>
                    Relatório
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {selected?.pending && (
        <UnavailableState
          title="Relatório ainda não disponível"
          message="A aula foi registrada, mas o resumo ainda não chegou. Tente novamente em instantes."
        />
      )}
      {selected?.report && (
        <pre className="report-json" style={{ maxHeight: 320, overflow: "auto" }}>
          {JSON.stringify(selected.report, null, 2)}
        </pre>
      )}
    </section>
  );
}
