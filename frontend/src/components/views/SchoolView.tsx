import { useEffect, useState } from "react";
import {
  Building2,
  Users,
  Flag,
  WifiOff,
  Wifi,
  Camera,
  Monitor,
  Info,
  Clock,
  Layers,
  Filter,
  ExternalLink,
  Radio,
  RefreshCw,
} from "lucide-react";
import { LoadingState, UnavailableState } from "../ui/EmptyState";
import { toFriendlyError } from "../../utils/friendlyError";

type Props = {
  active: boolean;
  onOpenLive?: () => void;
};

/**
 * Fetch de GET /dashboard/api/overview SOMENTE quando a tela está ativa.
 * Não entra no poll global de 2s. Falha silenciosa → UnavailableState.
 * Redesign visual — sem inventar agregação multi-turma.
 */
export function SchoolView({ active, onOpenLive }: Props) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [refreshedAt, setRefreshedAt] = useState<number | null>(null);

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
        if (!cancelled) {
          setData(json);
          setRefreshedAt(Date.now());
        }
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

  const present =
    session?.present_count != null ? Number(session.present_count) : null;
  const pending =
    observability?.pending_review != null
      ? Number(observability.pending_review)
      : null;
  const online = cameras?.online != null ? Number(cameras.online) : null;
  const total = cameras?.total != null ? Number(cameras.total) : null;
  const offline =
    online != null && total != null ? Math.max(0, total - online) : null;
  const items: any[] = Array.isArray(cameras?.items) ? cameras.items : [];
  const facesLast =
    cameras?.faces_last != null ? Number(cameras.faces_last) : null;

  const pipelineOn = Boolean(system?.pipeline_running);
  const edgeOk = system?.status === "ok" || online != null && online > 0;
  const sessionActive = Boolean(session?.session_id) && session?.status === "active";
  const sessionLabel = sessionActive
    ? "Sessão ativa neste dispositivo"
    : session?.session_id
      ? `Sessão: ${String(session.status || "registrada")}`
      : "Nenhuma sessão ativa neste momento";

  const updateLabel = refreshedAt
    ? new Date(refreshedAt).toLocaleTimeString("pt-BR", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })
    : "—";

  const shortSession = session?.session_id
    ? `${String(session.session_id).slice(0, 8)}…`
    : "—";

  return (
    <section className="school-view school-view--v2">
      <header className="sch-page-header">
        <div>
          <p className="sch-crumb">Escola · Visão operacional</p>
          <h1>Visão da escola</h1>
          <p className="muted">
            Painel deste dispositivo Edge — a visão multi-turma completa chega em fases
            posteriores.
          </p>
        </div>
        <div className="sch-page-actions">
          <span className="muted">Atualizado às {updateLabel}</span>
          <span className={`sch-badge ${edgeOk ? "on" : "off"}`}>
            <span className="dot" aria-hidden />
            {edgeOk ? "Dispositivo operacional" : "Aguardando sinal"}
          </span>
        </div>
      </header>

      {loading && <LoadingState label="Carregando visão da escola…" />}

      {!loading && err && (
        <UnavailableState
          title="Fonte não disponível"
          message="Não foi possível obter o resumo operacional deste dispositivo. As telas Ao vivo e Relatórios não são afetadas."
        />
      )}

      {!loading && !err && (
        <>
          <div className={`sch-status-banner ${edgeOk ? "live" : "idle"}`}>
            <div className="sch-status-left">
              <Info size={18} aria-hidden />
              <div>
                <strong>
                  <span className="dot" aria-hidden /> Ambiente local do Edge
                </strong>
                <p className="muted">
                  Indicadores abaixo referem-se somente a este dispositivo — sem inventar
                  dados de outras turmas ou escolas.
                </p>
              </div>
            </div>
            <div className="sch-status-metrics">
              <div>
                <span className="sch-label">Pipeline</span>
                <strong>{pipelineOn ? "Em execução" : "Parado / idle"}</strong>
              </div>
              <div>
                <span className="sch-label">Câmeras</span>
                <strong>
                  {online != null && total != null ? `${online} / ${total}` : "—"}
                </strong>
              </div>
              <div>
                <span className="sch-label">Sessão</span>
                <strong>{sessionActive ? "Ativa" : session?.session_id ? "Registrada" : "Ausente"}</strong>
              </div>
            </div>
          </div>

          <div className="sch-kpi-grid">
            <article className="sch-kpi tone-blue">
              <Users size={18} aria-hidden />
              <span className="sch-label">Alunos presentes</span>
              <strong>{present != null ? present : "—"}</strong>
              <span className="muted">sessão local deste dispositivo</span>
            </article>
            <article className={`sch-kpi ${pending && pending > 0 ? "tone-amber" : "tone-green"}`}>
              <Flag size={18} aria-hidden />
              <span className="sch-label">Eventos pendentes</span>
              <strong>{pending != null ? pending : "—"}</strong>
              <span className="muted">aguardando revisão humana</span>
            </article>
            <article className="sch-kpi tone-purple">
              <Wifi size={18} aria-hidden />
              <span className="sch-label">Câmeras online</span>
              <strong>{online != null && total != null ? `${online}/${total}` : "—"}</strong>
              <span className="muted">neste Edge</span>
            </article>
            <article className={`sch-kpi ${offline && offline > 0 ? "tone-red" : "tone-green"}`}>
              <WifiOff size={18} aria-hidden />
              <span className="sch-label">Dispositivos offline</span>
              <strong>{offline != null ? offline : "—"}</strong>
              <span className="muted">câmeras sem conexão</span>
            </article>
            <article className="sch-kpi tone-blue muted-card" title="Agregação escolar ainda não disponível">
              <Layers size={18} aria-hidden />
              <span className="sch-label">Turmas hoje</span>
              <strong className="soon">Em breve</strong>
              <span className="muted">visão escolar agregada</span>
            </article>
            <article className="sch-kpi tone-blue muted-card" title="Agregação escolar ainda não disponível">
              <Clock size={18} aria-hidden />
              <span className="sch-label">Aulas em andamento</span>
              <strong className="soon">Em breve</strong>
              <span className="muted">visão escolar agregada</span>
            </article>
          </div>

          <div className="sch-grid-2">
            <article className="sch-card">
              <header className="sch-card-head">
                <div className="sch-card-title-row">
                  <Radio size={18} aria-hidden />
                  <h3>Sessão atual neste dispositivo</h3>
                </div>
                <p className="muted">{sessionLabel}</p>
              </header>
              <dl className="sch-kv">
                <div>
                  <dt>Alunos com registro</dt>
                  <dd>{present != null ? present : "—"}</dd>
                </div>
                <div>
                  <dt>Status da sessão</dt>
                  <dd>
                    <span className={`pill ${sessionActive ? "good" : "muted"}`}>
                      {sessionActive ? "Ativa" : session?.status || "Sem sessão"}
                    </span>
                  </dd>
                </div>
                <div>
                  <dt>Faces no último frame</dt>
                  <dd>{facesLast != null ? facesLast : "—"}</dd>
                </div>
                <div>
                  <dt>Identificador (resumo)</dt>
                  <dd className="mono">{shortSession}</dd>
                </div>
              </dl>
              <div className="sch-actions-row">
                {onOpenLive ? (
                  <button type="button" className="btn sch-link-btn" onClick={onOpenLive}>
                    Ir para Ao vivo
                  </button>
                ) : null}
                <p className="muted sch-hint">
                  Relatório acumulado e sinais da aula ficam na aba Relatórios.
                </p>
              </div>
            </article>

            <article className="sch-card">
              <header className="sch-card-head">
                <div className="sch-card-title-row">
                  <Monitor size={18} aria-hidden />
                  <h3>Contexto do dispositivo</h3>
                </div>
                <p className="muted">Identificadores de configuração — não substituem o nome da escola.</p>
              </header>
              <dl className="sch-kv">
                <div>
                  <dt>Dispositivo</dt>
                  <dd className="mono">{system?.device_id || "—"}</dd>
                </div>
                <div>
                  <dt>Identificador escolar (config)</dt>
                  <dd className="mono">{system?.school_id || "—"}</dd>
                </div>
                <div>
                  <dt>Pipeline</dt>
                  <dd>{pipelineOn ? "Em execução" : "Idle"}</dd>
                </div>
                <div>
                  <dt>Modo</dt>
                  <dd>{system?.simulation_mode ? "Simulação" : "Produção / local"}</dd>
                </div>
              </dl>
              <details className="sch-tech">
                <summary>Ver detalhes técnicos</summary>
                <dl className="sch-tech-grid">
                  <div>
                    <dt>Session ID</dt>
                    <dd>{session?.session_id || "—"}</dd>
                  </div>
                  <div>
                    <dt>Versão</dt>
                    <dd>{system?.version || "—"}</dd>
                  </div>
                  <div>
                    <dt>Uptime (s)</dt>
                    <dd>{system?.uptime_seconds ?? "—"}</dd>
                  </div>
                  <div>
                    <dt>Supabase</dt>
                    <dd>{system?.supabase_enabled ? "habilitado" : "local"}</dd>
                  </div>
                </dl>
              </details>
            </article>
          </div>

          <div className="sch-grid-2">
            <article className="sch-card">
              <header className="sch-card-head">
                <div className="sch-card-title-row">
                  <Camera size={18} aria-hidden />
                  <h3>Dispositivos e câmeras</h3>
                </div>
                <p className="muted">
                  Status local deste Edge
                  {online != null && total != null ? ` · Online ${online} / ${total}` : ""}.
                </p>
              </header>
              {items.length === 0 && online == null ? (
                <p className="muted">Nenhuma câmera reportada neste momento.</p>
              ) : (
                <ul className="sch-device-list">
                  {items.length > 0
                    ? items.map((c: any, i: number) => {
                        const isOn = c.connected === true || c.online === true;
                        const isOff =
                          c.connected === false ||
                          c.online === false ||
                          c.status === "offline";
                        const on = isOn && !isOff;
                        return (
                          <li key={c.camera_id || i} className={on ? "on" : "off"}>
                            <span className="sch-cam-ico" aria-hidden>
                              <Camera size={16} />
                            </span>
                            <div>
                              <strong>{c.name || c.camera_id || `Câmera ${i + 1}`}</strong>
                              <span className="muted">
                                {c.faces != null ? `${c.faces} faces no último frame` : "sem amostra de faces"}
                              </span>
                            </div>
                            <span className={`pill ${on ? "good" : "danger"}`}>
                              {on ? "Online" : "Offline"}
                            </span>
                          </li>
                        );
                      })
                    : (
                      <li className="on">
                        <span className="sch-cam-ico" aria-hidden>
                          <Camera size={16} />
                        </span>
                        <div>
                          <strong>Câmeras do Edge</strong>
                          <span className="muted">resumo agregado</span>
                        </div>
                        <span className="pill good">
                          {online}/{total} online
                        </span>
                      </li>
                    )}
                </ul>
              )}
              <p className="muted sch-hint">
                Diagnóstico avançado:{" "}
                <a href="/debug/vision" className="inline-link">
                  /debug/vision
                </a>{" "}
                ·{" "}
                <a href="/dashboard-legacy" className="inline-link">
                  Painel legado <ExternalLink size={12} aria-hidden />
                </a>
              </p>
            </article>

            <article className="sch-card sch-card--future">
              <header className="sch-card-head">
                <div className="sch-card-title-row">
                  <Building2 size={18} aria-hidden />
                  <h3>Visão escolar completa</h3>
                </div>
                <p className="muted">Preparada para fases futuras — sem dados inventados.</p>
              </header>
              <ul className="sch-future-list">
                <li>
                  <Layers size={16} aria-hidden />
                  <div>
                    <strong>Turmas em andamento</strong>
                    <span>Agregação multi-turma ainda não disponível neste Edge.</span>
                  </div>
                  <span className="pill muted">Em breve</span>
                </li>
                <li>
                  <Filter size={16} aria-hidden />
                  <div>
                    <strong>Filtros escola / turno / série</strong>
                    <span>Sem dados agregados para filtrar neste dispositivo.</span>
                  </div>
                  <span className="pill muted">Em breve</span>
                </li>
                <li>
                  <RefreshCw size={16} aria-hidden />
                  <div>
                    <strong>Cobertura entre sessões</strong>
                    <span>Indicador de sessões com boa cobertura ainda não exposto.</span>
                  </div>
                  <span className="pill muted">Em breve</span>
                </li>
              </ul>
              <aside className="sch-callout" role="note">
                <Info size={16} aria-hidden />
                <p>
                  Use <strong>Ao vivo</strong> e <strong>Relatórios</strong> para acompanhar a
                  aula deste dispositivo. A visão escolar unificada dependerá de agregação
                  backend ainda não exposta.
                </p>
              </aside>
            </article>
          </div>

          <p className="sch-disclaimer muted">
            {data?.disclaimer ||
              "Indicadores estimados a partir de sinais visuais. Não constituem diagnóstico, avaliação psicológica ou comprovação de aprendizagem."}
          </p>
        </>
      )}
    </section>
  );
}
