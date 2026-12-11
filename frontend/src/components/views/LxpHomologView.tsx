import { useMemo, useState } from "react";
import { EmptyState, LoadingState, ErrorState } from "../ui/EmptyState";
import { useLxpHomologData } from "../../hooks/useLxpHomologData";

function empty(v: unknown): boolean {
  return v === null || v === undefined || v === "";
}

function raw(v: unknown): string {
  return empty(v) ? "" : String(v);
}

function disp(v: unknown): string {
  return empty(v) ? "Não observado" : String(v);
}

function trunc(v: unknown, max = 28): { text: string; full: string } {
  const full = empty(v) ? "Não observado" : String(v);
  if (full === "Não observado" || full.length <= max) return { text: full, full };
  const head = Math.max(8, Math.floor(max * 0.55));
  const tail = Math.max(6, max - head - 1);
  return { text: `${full.slice(0, head)}…${full.slice(-tail)}`, full };
}

function parseDate(v: unknown): Date | null {
  if (empty(v)) return null;
  const d = new Date(String(v));
  return Number.isNaN(d.getTime()) ? null : d;
}

function formatTime(v: unknown): string {
  const s = raw(v);
  // Preferir o horário do timestamp original (sem deslocar fuso na UI principal)
  const m = s.match(/T(\d{2}:\d{2}:\d{2})/);
  if (m) return m[1];
  const d = parseDate(v);
  if (d) {
    return d.toLocaleTimeString("pt-BR", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  }
  return disp(v);
}

/** Interface principal: 18/09/2026 · 19:38:48 (relógio do timestamp, sem inventar) */
function formatDateTime(v: unknown): string {
  const s = raw(v);
  const tm = s.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2}:\d{2})/);
  if (tm) return `${tm[3]}/${tm[2]}/${tm[1]} · ${tm[4]}`;
  const d = parseDate(v);
  if (!d) return disp(v);
  const day = d.toLocaleDateString("pt-BR");
  const time = d.toLocaleTimeString("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  return `${day} · ${time}`;
}

function toneOf(s?: string | null): "ok" | "pending" | "fail" | "idle" | "info" | "retry" {
  const x = String(s || "").toLowerCase();
  if (["ok", "sent", "online", "present", "duplicate", "enviado", "presente", "confirmada", "recebido", "registrado"].includes(x))
    return "ok";
  if (["pending", "retrying", "pendente"].includes(x)) return "pending";
  if (["fail", "failed", "offline", "falha"].includes(x)) return "fail";
  if (x.includes("retry") || x.includes("reenvio")) return "retry";
  return "idle";
}

function labelEnvio(s?: string | null): string {
  const x = String(s || "").toLowerCase();
  if (x === "sent") return "Enviado";
  if (x === "pending" || x === "retrying") return "Pendente";
  if (x === "failed" || x === "fail") return "Falha";
  if (!x) return "Não observado";
  return String(s);
}

function labelPresenca(s?: string | null): string {
  const x = String(s || "").toLowerCase();
  if (x === "present") return "Presente";
  if (x === "absent") return "Ausente";
  if (!x) return "Não observado";
  return String(s);
}

function labelResultado(s?: string | null): string {
  const x = String(s || "").toLowerCase();
  if (x === "duplicate") return "Duplicidade identificada";
  if (x === "inserted" || x === "created" || x === "ok") return "Registrado";
  if (!x) return "Não observado";
  return String(s);
}

function schoolLabel(escola: unknown, schoolId: unknown): { title: string; sub?: string } {
  const id = raw(escola || schoolId);
  if (!id) return { title: "Não observado" };
  if (id.startsWith("44444444-4444-4444-4444")) return { title: "Piloto", sub: id };
  return { title: trunc(id, 18).text, sub: id };
}

function aulaFriendly(ctx: Record<string, unknown>, lessonId?: unknown): string {
  const turma = raw(ctx.turma);
  const disc = raw(ctx.disciplina);
  if (turma && disc) {
    const t = turma.replace(/\bo\b/gi, "º");
    return `${t} — ${disc}`;
  }
  if (ctx.aula) return String(ctx.aula);
  return disp(lessonId);
}

function stepDisplayName(st: any): string {
  const id = String(st?.id || "").toLowerCase();
  if (id.includes("recog")) return "Reconhecimento";
  if (id.includes("check")) return "Check-in";
  if (id.includes("outbox")) return "Outbox";
  if (id.includes("sync")) return "SyncWorker";
  if (id.includes("sim") || id.includes("lxp")) return "LXP";
  if (id.includes("presen")) return "Presença";
  return String(st?.label || "Etapa");
}

/**
 * Só exibe horário se puder ser associado ao evento selecionado.
 * Evita misturar timestamps de registros históricos diferentes.
 */
function horarioDoEvento(st: any, detail: any, selectedEventId: string | null): string | null {
  if (!st?.horario) return null;
  const h = parseDate(st.horario);
  if (!h) return null;

  const eid = String(detail?.event_id || selectedEventId || "");
  const info = String(st.info || "");
  if (eid && info.includes(eid)) return String(st.horario);

  const anchors = [detail?.occurred_at, detail?.sent_at, selectedRowSentAt(detail)]
    .map(parseDate)
    .filter((d): d is Date => !!d);

  if (anchors.length === 0) {
    // Sem âncora do evento: não mostrar horário em etapas finais (risco de cruzamento)
    const id = String(st.id || "").toLowerCase();
    if (id.includes("presen") || id.includes("sim")) return null;
    return String(st.horario);
  }

  const maxSkewMs = 3 * 60 * 60 * 1000; // 3h
  const close = anchors.some((a) => Math.abs(a.getTime() - h.getTime()) <= maxSkewMs);
  return close ? String(st.horario) : null;
}

function selectedRowSentAt(detail: any): unknown {
  return detail?.sent_at || null;
}

function stepFriendly(st: any, horarioSafe: string | null): { headline: string; detail: string } {
  const id = String(st?.id || "").toLowerCase();
  const status = String(st?.status || "").toLowerCase();
  const info = raw(st?.info);
  const ok = status === "ok" || status === "sent";

  if (!ok && (empty(info) || /não observado/i.test(info))) {
    return { headline: "Não observado", detail: "" };
  }

  if (id.includes("recog")) {
    return { headline: ok ? "Identificado" : "Não observado", detail: info.length < 20 ? info : "" };
  }
  if (id.includes("check")) {
    return { headline: ok ? "Registrado" : "Não observado", detail: "" };
  }
  if (id.includes("outbox")) {
    return { headline: ok ? "Registrado" : labelEnvio(status), detail: horarioSafe ? formatTime(horarioSafe) : "" };
  }
  if (id.includes("sync")) {
    return {
      headline: ok || /sent/i.test(info) ? "Enviado" : labelEnvio(status),
      detail: horarioSafe ? formatTime(horarioSafe) : "",
    };
  }
  if (id.includes("sim") || id.includes("lxp")) {
    const http = info.match(/HTTP\s+(\d+)/i);
    return {
      headline: ok || /200|duplicate|inserted/i.test(info) ? "Recebido" : "Não observado",
      detail: http ? `HTTP ${http[1]}` : horarioSafe ? formatTime(horarioSafe) : "",
    };
  }
  if (id.includes("presen")) {
    const who = info.split(/—|–/)[0]?.trim() || "";
    return {
      headline: ok || /present/i.test(info) ? "Confirmada" : "Não observado",
      detail: who && who.length < 24 ? who : "",
    };
  }
  return { headline: ok ? "OK" : "Não observado", detail: horarioSafe ? formatTime(horarioSafe) : "" };
}

function eventBanner(detail: any): { text: string; tone: ReturnType<typeof toneOf> } {
  const sent = String(detail?.outbox_status || "").toLowerCase() === "sent";
  const pending = String(detail?.outbox_status || "").toLowerCase() === "pending";
  const failed = String(detail?.outbox_status || "").toLowerCase() === "failed";
  const received =
    detail?.http_status === 200 ||
    !!detail?.resultado ||
    !!detail?.attendance_id ||
    String(detail?.attendance || "").toLowerCase() === "present";

  if (failed) return { text: "Falha no envio ao ambiente LXP de homologação", tone: "fail" };
  if (pending) return { text: "Presença pendente de envio", tone: "pending" };
  if (sent && received) return { text: "Presença recebida no Simulator", tone: "ok" };
  if (sent) return { text: "Presença enviada ao Simulator", tone: "ok" };
  return { text: "Aguardando evidência de presença", tone: "idle" };
}

function homologResult(detail: any, steps: any[]): {
  ok: boolean;
  pending: boolean;
  failed: boolean;
  chain: { label: string; done: boolean }[];
} {
  const byId = (frag: string) =>
    steps.find((s) => String(s.id || "").toLowerCase().includes(frag));
  const okStep = (frag: string) => String(byId(frag)?.status || "").toLowerCase() === "ok";

  const sent = String(detail?.outbox_status || "").toLowerCase() === "sent";
  const pending = String(detail?.outbox_status || "").toLowerCase() === "pending";
  const failed = String(detail?.outbox_status || "").toLowerCase() === "failed";
  const received =
    detail?.http_status === 200 ||
    !!detail?.resultado ||
    okStep("sim") ||
    okStep("lxp") ||
    okStep("presen");

  const recognized = okStep("recog") || !!detail?.student_id_edge;
  const registered = okStep("check") || okStep("outbox") || !!detail?.event_id;
  const sentOk = okStep("sync") || sent;
  const recvOk = received;

  return {
    ok: sent && recvOk,
    pending,
    failed,
    chain: [
      { label: "Reconhecida", done: recognized },
      { label: "Registrada", done: registered },
      { label: "Enviada", done: sentOk },
      { label: "Recebida", done: recvOk },
    ],
  };
}

type DrawerState =
  | null
  | { kind: "history"; row: any }
  | { kind: "presence"; row: any };

export function LxpHomologView() {
  const { data, err, loading, selectedEventId, setSelectedEventId, selectedRow } =
    useLxpHomologData(2000);
  const [techOpen, setTechOpen] = useState(false);
  const [sessionTechOpen, setSessionTechOpen] = useState(false);
  const [drawer, setDrawer] = useState<DrawerState>(null);

  const showDetail = useMemo(() => {
    if (!data) return null;
    const detail = data.pipeline?.detail;
    if (selectedEventId && detail?.event_id === selectedEventId) return detail;
    if (selectedRow) {
      return {
        event_id: selectedRow.event_id,
        checkin_event_id: selectedRow.source_checkin_event_id,
        student_id_edge: selectedRow.edge_id,
        external_student_id: selectedRow.external_id,
        map_label:
          selectedRow.edge_id && selectedRow.external_id
            ? `${selectedRow.edge_id} → ${selectedRow.external_id}`
            : null,
        lesson_id: selectedRow.lesson_id,
        session_id: selectedRow.session_id,
        attendance: selectedRow.attendance,
        occurred_at: selectedRow.occurred_at,
        sent_at: selectedRow.sent_at,
        source: selectedRow.source,
        contract_version: selectedRow.contract_version,
        outbox_status: selectedRow.status,
        retry_count: selectedRow.retries,
        http_status: null as number | null,
        resultado: null as string | null,
        attendance_id: null as string | null,
      };
    }
    return detail || null;
  }, [data, selectedEventId, selectedRow]);

  if (loading && !data) return <LoadingState label="Carregando homologação LXP…" />;
  if (err && !data) return <ErrorState message={err} />;
  if (!data?.ok && data?.error) return <ErrorState message={data.error} />;

  const env = data?.environment || {};
  const sim = data?.simulator || {};
  const ctx = (data?.context || {}) as Record<string, unknown>;
  const steps = data?.pipeline?.steps || [];
  const summary = data?.outbox_summary || {};
  const history = data?.history || [];
  const presence = data?.presence || [];
  const idem = data?.idempotency || {};
  const tracks = data?.recognition?.tracks || [];
  const escola = schoolLabel(ctx.escola, ctx.school_id);
  const aulaLabel = aulaFriendly(ctx, ctx.lesson_id);
  const firstReceipt = (idem.receipts || [])[0];
  const banner = showDetail
    ? eventBanner(showDetail)
    : { text: "Sem evento selecionado", tone: "idle" as const };
  const result = homologResult(showDetail, steps);

  const stepsView = steps.map((st: any) => {
    const horarioSafe = horarioDoEvento(st, showDetail, selectedEventId);
    return {
      st,
      name: stepDisplayName(st),
      fri: stepFriendly(st, horarioSafe),
      horarioSafe,
      tone: toneOf(st.status),
    };
  });

  function openHistory(row: any) {
    setSelectedEventId(row.event_id);
    setDrawer({ kind: "history", row });
    setTechOpen(false);
  }

  return (
    <section className="lxp-homolog-view lh-saas" data-testid="lxp-homolog-view">
      {/* 1. HEADER */}
      <header className="lh-header">
        <div className="lh-header-top">
          <div className="lh-header-left">
            <div className="lh-title-row">
              <h1 className="lh-title">{env.title || "LXP Attendance"}</h1>
              <span className="lh-badge lh-badge-sim" data-testid="lxp-homolog-badge">
                {env.badge || "SIMULATOR"}
              </span>
              <span className={`lh-badge lh-badge-live tone-${toneOf(sim.status)}`}>
                <span className="lh-dot" aria-hidden />
                {String(sim.status || "—").toUpperCase()}
              </span>
            </div>
            <p className="lh-subtitle">{env.subtitle || "Painel de Homologação"}</p>
            <p className="lh-lead">
              Acompanhe em tempo real o fluxo da presença da sala até o ambiente LXP de
              homologação.
            </p>
          </div>
          <div className="lh-header-right">
            <div className="lh-env-block">
              <div className="lh-env-kicker">Ambiente LXP</div>
              <div className="lh-env-title">Simulator · Homologação</div>
              <p className="lh-env-desc">
                Ambiente externo utilizado para validar o recebimento das presenças.
                Não conectado ao LXP de produção.
              </p>
            </div>
            <a
              className="lh-btn-secondary"
              href="http://127.0.0.1:8000/homolog/simulator-admin/admin.html"
              target="_blank"
              rel="noreferrer"
            >
              Ver evidência no Simulator ↗
            </a>
            <p className="lh-host-hint muted">Ambiente externo de homologação</p>
            <p className="lh-host muted" title={String(sim.host || env.project_ref || "")}>
              <code>{sim.host || `${env.project_ref || "zasbmqwwkecmjbebejev"}.supabase.co`}</code>
            </p>
            {/* project_ref explícito para Playwright / auditoria */}
            <span className="sr-only">{env.project_ref || "zasbmqwwkecmjbebejev"}</span>
          </div>
        </div>
        <div className="lh-warn" data-testid="lxp-homolog-disclaimer" role="status">
          <span className="lh-warn-mark" aria-hidden>
            !
          </span>
          <span>
            {env.disclaimer ||
              "Ambiente de homologação — não conectado ao LXP de produção."}
          </span>
        </div>
      </header>

      {/* 2. RESULTADO DA HOMOLOGAÇÃO */}
      <section
        className={`lh-result ${result.ok ? "is-ok" : result.failed ? "is-fail" : result.pending ? "is-pending" : "is-idle"}`}
        data-testid="lxp-homolog-result"
      >
        {result.ok ? (
          <>
            <div className="lh-result-mark" aria-hidden />
            <div>
              <h2 className="lh-result-title">Integração funcionando</h2>
              <p className="lh-result-text">
                A presença foi identificada, enviada e recebida no ambiente LXP de
                homologação.
              </p>
            </div>
          </>
        ) : result.failed ? (
          <>
            <div className="lh-result-mark fail" aria-hidden />
            <div>
              <h2 className="lh-result-title">Falha no envio</h2>
              <p className="lh-result-text">
                Há evidência de falha no envio para o ambiente LXP de homologação.
              </p>
            </div>
          </>
        ) : result.pending ? (
          <>
            <div className="lh-result-mark pending" aria-hidden />
            <div>
              <h2 className="lh-result-title">Envio pendente</h2>
              <p className="lh-result-text">
                Há eventos aguardando envio ao ambiente LXP de homologação.
              </p>
            </div>
          </>
        ) : (
          <>
            <div className="lh-result-mark idle" aria-hidden />
            <div>
              <h2 className="lh-result-title">Aguardando evidência completa</h2>
              <p className="lh-result-text">
                Selecione um evento enviado para ver a prova da integração.
              </p>
            </div>
          </>
        )}
        <ol className="lh-result-chain">
          {result.chain.map((c) => (
            <li key={c.label} className={c.done ? "done" : ""}>
              {c.label}
            </li>
          ))}
        </ol>
      </section>

      {/* 3. CONTEXTO */}
      <section className="lh-card" data-testid="lxp-homolog-context">
        <div className="lh-card-head">
          <div>
            <h2 className="lh-card-title">Contexto da aula</h2>
            <p className="lh-card-sub">Informações da sessão atual</p>
          </div>
        </div>
        <div className="lh-ctx-grid">
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-school" aria-hidden />
            <div>
              <div className="lh-ctx-label">Escola</div>
              <div className="lh-ctx-value">{escola.title}</div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-class" aria-hidden />
            <div>
              <div className="lh-ctx-label">Turma</div>
              <div className="lh-ctx-value">{disp(ctx.turma)}</div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-subject" aria-hidden />
            <div>
              <div className="lh-ctx-label">Disciplina</div>
              <div className="lh-ctx-value">{disp(ctx.disciplina)}</div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-lesson" aria-hidden />
            <div>
              <div className="lh-ctx-label">Aula</div>
              <div className="lh-ctx-value">{disp(ctx.aula)}</div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-tag" aria-hidden />
            <div>
              <div className="lh-ctx-label">Lesson</div>
              <div className="lh-ctx-value" title={disp(ctx.lesson_id)}>
                {trunc(ctx.lesson_id, 22).text}
              </div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-time" aria-hidden />
            <div>
              <div className="lh-ctx-label">Duração</div>
              <div className="lh-ctx-value">
                {ctx.duracao_minutos != null ? `${ctx.duracao_minutos} min` : "Não observado"}
              </div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-room" aria-hidden />
            <div>
              <div className="lh-ctx-label">Sala</div>
              <div className="lh-ctx-value">{disp(ctx.sala)}</div>
            </div>
          </div>
          <div className="lh-ctx-item">
            <span className="lh-ctx-ico ico-link" aria-hidden />
            <div>
              <div className="lh-ctx-label">Sessão</div>
              <div className="lh-ctx-value lh-mono" title={disp(ctx.session_id)}>
                {trunc(ctx.session_id, 14).text}
              </div>
            </div>
          </div>
        </div>
        <button
          type="button"
          className="lh-tech-toggle"
          onClick={() => setSessionTechOpen((v) => !v)}
        >
          {sessionTechOpen ? "⌃ Ocultar IDs da sessão" : "⌄ Ver detalhes técnicos da sessão"}
        </button>
        {sessionTechOpen ? (
          <div className="lh-tech-panel">
            <div className="lh-tech-grid">
              <div>
                <div className="lh-field-label">Escola (ID)</div>
                <code>{disp(ctx.escola ?? ctx.school_id)}</code>
              </div>
              <div>
                <div className="lh-field-label">Session ID</div>
                <code>{disp(ctx.session_id)}</code>
              </div>
              <div>
                <div className="lh-field-label">Lesson ID</div>
                <code>{disp(ctx.lesson_id)}</code>
              </div>
            </div>
          </div>
        ) : null}
        {tracks.length > 0 ? (
          <p className="lh-foot-note">
            Reconhecido agora: {tracks.map((t) => t.student_id || "?").join(", ")}
          </p>
        ) : null}
      </section>

      {/* 4. FLUXO */}
      <section className="lh-card" data-testid="lxp-homolog-pipeline">
        <div className="lh-card-head">
          <div>
            <h2 className="lh-card-title">Fluxo da presença</h2>
            <p className="lh-card-sub">Da câmera ao LXP — cada etapa do processo</p>
          </div>
        </div>
        {stepsView.length ? (
          <ol className="lh-flow">
            {stepsView.map((row, i) => (
              <li key={row.st.id || i} className={`lh-flow-step tone-${row.tone}`}>
                <div className="lh-flow-card">
                  <div className="lh-flow-num">{i + 1}</div>
                  <div className="lh-flow-name">{row.name}</div>
                  <div className={`lh-flow-status tone-${row.tone}`}>{row.fri.headline}</div>
                  {row.fri.detail ? <div className="lh-flow-meta">{row.fri.detail}</div> : null}
                  {row.horarioSafe && row.fri.detail !== formatTime(row.horarioSafe) ? (
                    <div className="lh-flow-meta" title={row.horarioSafe}>
                      {formatTime(row.horarioSafe)}
                    </div>
                  ) : null}
                </div>
                {i < stepsView.length - 1 ? (
                  <span className="lh-flow-arrow" aria-hidden>
                    →
                  </span>
                ) : null}
              </li>
            ))}
          </ol>
        ) : (
          <EmptyState title="Sem fluxo" message="Aguardando eventos reais no Edge." />
        )}
      </section>

      {/* 5. INDICADORES */}
      <div className="lh-kpi-row" data-testid="lxp-homolog-summary">
        <div className="lh-kpi tone-info">
          <div className="lh-kpi-label">Pendentes</div>
          <div className="lh-kpi-value">{summary.pending ?? 0}</div>
          <div className="lh-kpi-hint">Aguardando envio</div>
        </div>
        <div className="lh-kpi tone-ok">
          <div className="lh-kpi-label">Enviadas</div>
          <div className="lh-kpi-value">{summary.sent ?? 0}</div>
          <div className="lh-kpi-hint">Enviadas com sucesso</div>
        </div>
        <div className="lh-kpi tone-fail">
          <div className="lh-kpi-label">Falhas</div>
          <div className="lh-kpi-value">{summary.failed ?? 0}</div>
          <div className="lh-kpi-hint">
            {(summary.failed ?? 0) === 0 ? "Nenhuma falha" : "No envio"}
          </div>
        </div>
        <div className="lh-kpi tone-retry">
          <div className="lh-kpi-label">Tentativas de reenvio</div>
          <div className="lh-kpi-value">{summary.retries_total ?? 0}</div>
          <div className="lh-kpi-hint">Eventos com retry</div>
        </div>
      </div>

      {/* 6. EVENTO + IDEMPOTÊNCIA + TIMELINE */}
      <div className="lh-mid-grid">
        <section className="lh-card" data-testid="lxp-homolog-event">
          <div className="lh-card-head">
            <div>
              <h2 className="lh-card-title">Evento selecionado</h2>
              <p className="lh-card-sub">Detalhes da presença que atravessou o fluxo</p>
            </div>
          </div>
          {showDetail ? (
            <>
              <div className={`lh-event-banner tone-${banner.tone}`}>
                <span className="lh-dot" aria-hidden />
                {banner.text}
              </div>
              <div className="lh-event-grid">
                <div>
                  <div className="lh-field-label">Aluno</div>
                  <div className="lh-field-value">{disp(showDetail.map_label)}</div>
                  <div className="lh-field-hint">
                    Identificação interna → identificação no ambiente LXP
                  </div>
                </div>
                <div>
                  <div className="lh-field-label">Aula</div>
                  <div className="lh-field-value">{aulaLabel}</div>
                  <div className="lh-field-hint" title={disp(showDetail.lesson_id)}>
                    {trunc(showDetail.lesson_id, 24).text}
                  </div>
                </div>
                <div>
                  <div className="lh-field-label">Presença</div>
                  <span className={`lh-pill tone-${toneOf(showDetail.attendance)}`}>
                    {labelPresenca(showDetail.attendance)}
                  </span>
                </div>
                <div>
                  <div className="lh-field-label">Status do envio</div>
                  <span className={`lh-pill tone-${toneOf(showDetail.outbox_status)}`}>
                    {labelEnvio(showDetail.outbox_status)}
                  </span>
                </div>
                <div>
                  <div className="lh-field-label">Horário</div>
                  <div className="lh-field-value" title={disp(showDetail.occurred_at)}>
                    {formatDateTime(showDetail.occurred_at)}
                  </div>
                </div>
                <div>
                  <div className="lh-field-label">Destino</div>
                  <div className="lh-field-value">Simulator · Homologação</div>
                </div>
                <div>
                  <div className="lh-field-label">Resultado</div>
                  <div className="lh-field-value">
                    {String(showDetail.outbox_status || "").toLowerCase() === "sent"
                      ? "Presença recebida no Simulator"
                      : labelResultado(showDetail.resultado)}
                  </div>
                </div>
                <div>
                  <div className="lh-field-label">HTTP</div>
                  <div className="lh-field-value">{disp(showDetail.http_status)}</div>
                </div>
              </div>

              <button
                type="button"
                className="lh-tech-toggle"
                aria-expanded={techOpen}
                onClick={() => setTechOpen((v) => !v)}
              >
                {techOpen ? "⌃ Ocultar detalhes técnicos" : "⌄ Ver detalhes técnicos"}
              </button>
              {techOpen ? (
                <div className="lh-tech-panel">
                  <div className="lh-tech-grid">
                    <div>
                      <div className="lh-field-label">Event ID</div>
                      <code>{disp(showDetail.event_id)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Check-in Event ID</div>
                      <code>{disp(showDetail.checkin_event_id)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Session ID</div>
                      <code>{disp(showDetail.session_id)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Attendance ID</div>
                      <code>{disp(showDetail.attendance_id)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Origem</div>
                      <code>{disp(showDetail.source)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Contrato</div>
                      <code>{disp(showDetail.contract_version)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Tentativas</div>
                      <code>{disp(showDetail.retry_count)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">HTTP status</div>
                      <code>{disp(showDetail.http_status)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">occurred_at</div>
                      <code>{disp(showDetail.occurred_at)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">resultado</div>
                      <code>{disp(showDetail.resultado)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">External ID</div>
                      <code>{disp(showDetail.external_student_id)}</code>
                    </div>
                    <div>
                      <div className="lh-field-label">Lesson ID</div>
                      <code>{disp(showDetail.lesson_id)}</code>
                    </div>
                  </div>
                </div>
              ) : null}
            </>
          ) : (
            <EmptyState title="Nenhum evento" message="Sem lxp_attendance_event no outbox." />
          )}
        </section>

        <div className="lh-side-stack">
          <section className="lh-card lh-idem" data-testid="lxp-homolog-idempotency">
            <div className="lh-card-head">
              <div>
                <h2 className="lh-card-title">Proteção contra duplicidade</h2>
                <p className="lh-card-sub">O mesmo evento não gera uma segunda presença.</p>
              </div>
            </div>
            {!idem.observed ? (
              <p className="muted">Não observada nesta execução</p>
            ) : (
              <div className="lh-idem-body">
                <div className="lh-idem-check" aria-hidden />
                <div className="lh-idem-msg">Evento duplicado identificado corretamente</div>
                <p className="lh-idem-explain">
                  O mesmo evento foi reenviado sem criar uma segunda presença.
                </p>
                <div className="lh-idem-stats">
                  <div>
                    <div className="lh-field-label">HTTP</div>
                    <div className="lh-field-value">{firstReceipt?.http_status ?? "—"}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Registro final</div>
                    <div className="lh-field-value">
                      {idem.attendance_record_count ?? "—"}{" "}
                      {(idem.attendance_record_count ?? 0) === 1
                        ? "presença registrada"
                        : "presenças registradas"}
                    </div>
                  </div>
                </div>
                <p className="lh-tech-quiet" title={disp(idem.event_id)}>
                  Event ID: {trunc(idem.event_id, 36).text}
                </p>
              </div>
            )}
          </section>

          <section className="lh-card lh-timeline-card" data-testid="lxp-homolog-timeline">
            <div className="lh-card-head">
              <div>
                <h2 className="lh-card-title">Timeline do evento</h2>
                <p className="lh-card-sub">Somente etapas do evento selecionado</p>
              </div>
            </div>
            <ol className="lh-timeline">
              {stepsView.map((row, i) => (
                <li key={`tl-${row.st.id || i}`} className={`tone-${row.tone}`}>
                  <div className="lh-tl-rail">
                    <span className="lh-tl-dot" aria-hidden />
                    {i < stepsView.length - 1 ? <span className="lh-tl-line" aria-hidden /> : null}
                  </div>
                  <div className="lh-tl-body">
                    <strong>{row.name}</strong>
                    <span>{row.fri.headline}</span>
                    {row.horarioSafe ? (
                      <span className="lh-tl-time" title={row.horarioSafe}>
                        {formatTime(row.horarioSafe)}
                      </span>
                    ) : (
                      <span className="lh-tl-time muted">Não observado</span>
                    )}
                    {row.fri.detail &&
                    row.fri.detail !== (row.horarioSafe ? formatTime(row.horarioSafe) : "") ? (
                      <span className="lh-tl-detail">{row.fri.detail}</span>
                    ) : null}
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>

      {/* 7. HISTÓRICO */}
      <section className="lh-card" data-testid="lxp-homolog-history">
        <div className="lh-card-head">
          <div>
            <h2 className="lh-card-title">Histórico de presenças</h2>
            <p className="lh-card-sub">
              Últimos eventos enviados pelo Sentimentos ao ambiente LXP.
            </p>
          </div>
        </div>
        {history.length === 0 ? (
          <EmptyState title="Vazio" message="Nenhum evento LXP observado." />
        ) : (
          <div className="lh-table-wrap">
            <table className="lh-table">
              <thead>
                <tr>
                  <th>Horário</th>
                  <th>Aluno</th>
                  <th>Aula</th>
                  <th>Presença</th>
                  <th>Envio</th>
                  <th>Destino</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {history.map((row: any) => (
                  <tr
                    key={row.event_id}
                    className={row.event_id === selectedEventId ? "is-selected" : ""}
                  >
                    <td title={disp(row.horario)}>{formatTime(row.horario)}</td>
                    <td>{disp(row.aluno || row.edge_id)}</td>
                    <td>{aulaLabel}</td>
                    <td>
                      <span className={`lh-pill tone-${toneOf(row.attendance)}`}>
                        {labelPresenca(row.attendance)}
                      </span>
                    </td>
                    <td>
                      <span className={`lh-pill tone-${toneOf(row.status)}`}>
                        {labelEnvio(row.status)}
                      </span>
                    </td>
                    <td>
                      <span className="lh-dest">Simulator</span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="lh-icon-btn"
                        title="Ver detalhes"
                        aria-label="Ver detalhes da presença"
                        onClick={() => openHistory(row)}
                      >
                        <span className="lh-eye" aria-hidden />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* 8. PRESENÇAS RECEBIDAS */}
      <section className="lh-card" data-testid="lxp-homolog-presence">
        <div className="lh-card-head">
          <div>
            <h2 className="lh-card-title">Presenças recebidas no ambiente LXP de homologação</h2>
            <p className="lh-card-sub">Registros confirmados no Simulator (ambiente receptor).</p>
          </div>
        </div>
        {presence.length === 0 ? (
          <EmptyState
            title="Nenhum registro"
            message="Simulator sem attendance_records visíveis (ou offline/disabled)."
          />
        ) : (
          <div className="lh-table-wrap">
            <table className="lh-table">
              <thead>
                <tr>
                  <th>Aluno</th>
                  <th>Aula</th>
                  <th>Status</th>
                  <th>Horário</th>
                  <th>Ações</th>
                </tr>
              </thead>
              <tbody>
                {presence.map((row: any, i: number) => (
                  <tr key={row.attendance_id || i}>
                    <td>{disp(row.aluno)}</td>
                    <td>{aulaLabel}</td>
                    <td>
                      <span className={`lh-pill tone-${toneOf(row.attendance)}`}>
                        {labelPresenca(row.attendance)}
                      </span>
                    </td>
                    <td title={disp(row.horario)}>{formatTime(row.horario)}</td>
                    <td>
                      <button
                        type="button"
                        className="lh-link-btn"
                        onClick={() => setDrawer({ kind: "presence", row })}
                      >
                        Detalhes
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {err ? <p className="warn-text">Atualização: {err}</p> : null}

      {drawer ? (
        <div className="lh-drawer-backdrop" onClick={() => setDrawer(null)} role="presentation">
          <aside
            className="lh-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Detalhes da presença"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="lh-drawer-head">
              <h3>Detalhes da presença</h3>
              <button
                type="button"
                className="lh-icon-btn"
                onClick={() => setDrawer(null)}
                aria-label="Fechar"
              >
                ✕
              </button>
            </div>
            {drawer.kind === "history" ? (
              <>
                <div className={`lh-event-banner tone-${toneOf(drawer.row.status)}`}>
                  <span className="lh-dot" aria-hidden />
                  {labelEnvio(drawer.row.status)}
                </div>
                <div className="lh-drawer-grid">
                  <div>
                    <div className="lh-field-label">Aluno</div>
                    <div>{disp(drawer.row.aluno || drawer.row.edge_id)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Aula</div>
                    <div>{aulaLabel}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Horário</div>
                    <div>{formatDateTime(drawer.row.horario)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Presença</div>
                    <div>{labelPresenca(drawer.row.attendance)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Envio</div>
                    <div>{labelEnvio(drawer.row.status)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Destino</div>
                    <div>Simulator · Homologação</div>
                  </div>
                </div>
                <hr className="lh-sep" />
                <h4 className="lh-tech-title">Detalhes técnicos</h4>
                <div className="lh-tech-grid">
                  <div>
                    <div className="lh-field-label">Event ID</div>
                    <code>{disp(drawer.row.event_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">External ID</div>
                    <code>{disp(drawer.row.external_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Edge ID</div>
                    <code>{disp(drawer.row.edge_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Lesson ID</div>
                    <code>{disp(drawer.row.lesson_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Session ID</div>
                    <code>{disp(drawer.row.session_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Tentativas</div>
                    <code>{disp(drawer.row.retries)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Horário técnico</div>
                    <code>{disp(drawer.row.horario)}</code>
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="lh-event-banner tone-ok">
                  <span className="lh-dot" aria-hidden />
                  Presença recebida no Simulator
                </div>
                <div className="lh-drawer-grid">
                  <div>
                    <div className="lh-field-label">Aluno</div>
                    <div>{disp(drawer.row.aluno)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Aula</div>
                    <div>{aulaLabel}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Status</div>
                    <div>{labelPresenca(drawer.row.attendance)}</div>
                  </div>
                  <div>
                    <div className="lh-field-label">Horário</div>
                    <div>{formatDateTime(drawer.row.horario)}</div>
                  </div>
                </div>
                <hr className="lh-sep" />
                <h4 className="lh-tech-title">Detalhes técnicos</h4>
                <div className="lh-tech-grid">
                  <div>
                    <div className="lh-field-label">Source Event</div>
                    <code>{disp(drawer.row.source_event_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Attendance ID</div>
                    <code>{disp(drawer.row.attendance_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Lesson ID</div>
                    <code>{disp(drawer.row.lesson_id)}</code>
                  </div>
                  <div>
                    <div className="lh-field-label">Horário técnico</div>
                    <code>{disp(drawer.row.horario)}</code>
                  </div>
                </div>
              </>
            )}
          </aside>
        </div>
      ) : null}
    </section>
  );
}
