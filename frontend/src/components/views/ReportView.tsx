import { Fragment, useMemo, useState } from "react";
import {
  Users,
  Clock,
  Eye,
  AlertTriangle,
  Flag,
  Download,
  Building2,
  GraduationCap,
  BookOpen,
  Monitor,
  Calendar,
  Info,
  Search,
  ChevronRight,
  ChevronDown,
} from "lucide-react";
import { ClimateBars } from "../ClimateBars";
import { SessionAnswers } from "../SessionAnswers";
import { StudentRowExpand } from "../StudentRowExpand";
import { EmptyState } from "../ui/EmptyState";
import { Pagination } from "../ui/Pagination";
import { DistributionBars } from "../report/DistributionBars";
import { BehavioralSignalsCard } from "../report/BehavioralSignalsCard";
import { SessionInsightCard } from "../report/SessionInsightCard";
import { ReportTimelineCard } from "../report/ReportTimelineCard";
import { countReviewEvents } from "../../utils/events";
import { exprLabel, fmtDur, fmtPct } from "../../labels";
import { loadAulaMeta, formatClockFromUnix } from "../../utils/aulaMeta";

type Props = {
  report: any;
  summary: any;
  students: any[];
  events: any[];
  tracks: any[];
  status: any;
  timeline: any[];
  lastUpdateLabel?: string;
};

type SectionId = "summary" | "presence" | "signals" | "quality" | "climate" | "students";

const SECTIONS: { id: SectionId; label: string }[] = [
  { id: "summary", label: "Resumo" },
  { id: "presence", label: "Presença" },
  { id: "signals", label: "Sinais visuais" },
  { id: "quality", label: "Qualidade" },
  { id: "climate", label: "Clima aparente" },
  { id: "students", label: "Por aluno" },
];

const PAGE_SIZE = 12;

function shortId(id: string | undefined | null): string {
  if (!id) return "";
  const s = String(id);
  return s.length > 10 ? `${s.slice(0, 8)}…` : s;
}

function dominantBucket(
  pairs: { label: string; seconds: number }[]
): string {
  const sorted = [...pairs].sort((a, b) => b.seconds - a.seconds);
  if (!sorted.length || sorted[0].seconds <= 0) return "sem predominância clara";
  return sorted[0].label;
}

function predominantAttention(profile: Record<string, number>): string {
  return dominantBucket([
    { label: "Alta", seconds: Number(profile.attention_high_seconds) || 0 },
    { label: "Moderada", seconds: Number(profile.attention_moderate_seconds) || 0 },
    { label: "Baixa", seconds: Number(profile.attention_low_seconds) || 0 },
  ]);
}

function predominantExpression(profile: Record<string, number>): string {
  return dominantBucket([
    { label: "Positiva", seconds: Number(profile.expression_positive_seconds) || 0 },
    { label: "Neutra", seconds: Number(profile.expression_neutral_seconds) || 0 },
    { label: "Negativa", seconds: Number(profile.expression_negative_seconds) || 0 },
  ]);
}

export function ReportView({
  report,
  summary: _summary,
  students,
  events,
  tracks,
  status,
  timeline: _timeline,
  lastUpdateLabel,
}: Props) {
  const [section, setSection] = useState<SectionId>("summary");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [filterPresence, setFilterPresence] = useState<"all" | "present" | "detected">("all");
  const [showTech, setShowTech] = useState(false);

  const aulaMeta = useMemo(() => loadAulaMeta(), []);
  const lessonCtx = status?.lesson_context || null;
  const session = status?.session || {};
  const sessionActive = Boolean(session?.session_id) && status?.runtime_mode !== "stopped";

  const reportStudents = report?.students?.length ? report.students : students || [];
  const climateHist = report?.climate_history || {};
  const identified = reportStudents.filter((s: any) => s.student_id);
  const rosterLen = Array.isArray(lessonCtx?.roster) ? lessonCtx.roster.length : 0;
  const presentCount = report?.students_count ?? identified.length;
  const presentLabel =
    rosterLen > 0 ? `${presentCount} de ${rosterLen}` : String(presentCount ?? 0);

  const reviewCount = countReviewEvents({
    tracks,
    events,
    reportEventsOpen: report?.events_open,
    kpiActiveEvents: status?.kpis?.active_events,
  });

  const profile = report?.observation_profile || {};
  const classCats = report?.time_by_category || [];
  const durationSec =
    Number(report?.duration_seconds) ||
    Number(session?.t_seconds) ||
    Number(status?.session?.elapsed_seconds) ||
    0;
  const inconclusiveSec = Number(profile.inconclusive_seconds) || 0;
  const presenceProfileSec = Number(profile.presence_seconds) || 0;
  const presenceTotalSec = reportStudents.reduce(
    (acc: number, s: any) => acc + (Number(s.presence_seconds) || 0),
    0
  );
  const pctBase =
    durationSec > 0
      ? durationSec
      : presenceProfileSec > 0
        ? presenceProfileSec
        : presenceTotalSec > 0
          ? presenceTotalSec
          : 0;
  const inconclusivePct =
    pctBase > 0 ? Math.round((inconclusiveSec / pctBase) * 100) : null;

  const escola =
    lessonCtx?.school_name ||
    lessonCtx?.organization_name ||
    (lessonCtx?.school_id ? "Escola vinculada" : null) ||
    "Não configurada";
  const turma = lessonCtx?.class_group_name || aulaMeta.turma || "Não configurada";
  const disciplina = lessonCtx?.subject_name || aulaMeta.disciplina || "Não configurada";
  const aulaTitle =
    lessonCtx?.title ||
    (aulaMeta.externalLessonId ? `Aula ${aulaMeta.externalLessonId}` : null) ||
    "Sessão atual";
  const dataLabel = (() => {
    const started = session?.started_at;
    if (started) {
      try {
        return new Date(Number(started) * 1000).toLocaleDateString("pt-BR");
      } catch {
        /* fallthrough */
      }
    }
    return new Date().toLocaleDateString("pt-BR");
  })();
  const startClock = formatClockFromUnix(session?.started_at ?? null);

  const updateFull = (() => {
    if (!lastUpdateLabel) return "—";
    try {
      const d = new Date();
      const date = d.toLocaleDateString("pt-BR");
      return `${date} às ${lastUpdateLabel}`;
    } catch {
      return lastUpdateLabel;
    }
  })();

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = [...reportStudents];
    if (filterPresence === "present") list = list.filter((s) => s.student_id);
    if (filterPresence === "detected") list = list.filter((s) => !s.student_id);
    if (q) {
      list = list.filter((s) =>
        String(s.full_name || s.student_id || "").toLowerCase().includes(q)
      );
    }
    list.sort((a, b) => String(a.full_name || "").localeCompare(String(b.full_name || "")));
    return list;
  }, [reportStudents, search, filterPresence]);

  const total = filtered.length;
  const pageSafe = Math.min(page, Math.max(1, Math.ceil(total / PAGE_SIZE) || 1));
  const pageItems = filtered.slice((pageSafe - 1) * PAGE_SIZE, pageSafe * PAGE_SIZE);
  const toggle = (key: string) => setExpanded((prev) => (prev === key ? null : key));

  const catSeconds = (id: string) =>
    Number(classCats.find((c: any) => c.category_id === id)?.total_seconds) || 0;

  if (!report) {
    return (
      <section className="report-view report-view--v2">
        <header className="rpt-page-header">
          <div>
            <p className="rpt-crumb">Relatórios</p>
            <h1>Relatório da aula</h1>
            <p className="muted">Acompanhe o comportamento da turma durante a sessão.</p>
          </div>
        </header>
        <EmptyState
          title="Aguardando dados da sessão"
          message="Ainda não há dados nesta sessão. Deixe a câmera rodar alguns minutos."
          hint="O relatório é montado a partir da sessão ativa — sem inventar valores."
        />
      </section>
    );
  }

  const attentionRows = [
    { id: "high", label: "Alta", seconds: Number(profile.attention_high_seconds) || 0, color: "#32D583" },
    { id: "mod", label: "Moderada", seconds: Number(profile.attention_moderate_seconds) || 0, color: "#F5C451" },
    { id: "low", label: "Baixa (amostrada)", seconds: Number(profile.attention_low_seconds) || 0, color: "#F05D68" },
    { id: "inc", label: "Inconclusiva", seconds: inconclusiveSec, color: "#8FAEC2" },
  ];

  const expressionRows = [
    { id: "neu", label: "Neutra", seconds: Number(profile.expression_neutral_seconds) || 0, color: "#2EA8FF" },
    { id: "pos", label: "Positiva", seconds: Number(profile.expression_positive_seconds) || 0, color: "#32D583" },
    { id: "neg", label: "Negativa", seconds: Number(profile.expression_negative_seconds) || 0, color: "#F05D68" },
    { id: "inc", label: "Inconclusiva", seconds: inconclusiveSec, color: "#8FAEC2" },
  ];

  return (
    <section className="report-view report-view--v2">
      <header className="rpt-page-header">
        <div>
          <p className="rpt-crumb">Relatórios · Resumo da aula</p>
          <h1>Relatório da aula</h1>
          <p className="muted">Acompanhe o comportamento da turma durante a sessão.</p>
        </div>
        <div className="rpt-page-actions">
          <button
            type="button"
            className="btn rpt-export"
            disabled={status?.runtime_mode !== "demo"}
            title={
              status?.runtime_mode === "demo"
                ? "Exportar CSV (modo demonstração)"
                : "Exportação CSV disponível apenas no modo demonstração"
            }
            onClick={() => {
              if (status?.runtime_mode === "demo") {
                window.open("/api/v1/demo/report.csv", "_blank");
              }
            }}
          >
            <Download size={16} strokeWidth={1.75} aria-hidden />
            Exportar relatório
          </button>
          <div className="rpt-update-meta">
            <span className="muted">Última atualização: {updateFull}</span>
            <span className={`rpt-live-badge ${sessionActive ? "on" : "off"}`}>
              <span className="dot" aria-hidden />
              {sessionActive ? "Em andamento" : "Sessão encerrada"}
            </span>
          </div>
        </div>
      </header>

      <div className="rpt-context-strip" aria-label="Contexto da aula">
        <div className="rpt-ctx-card">
          <Building2 size={16} aria-hidden />
          <div>
            <span className="rpt-ctx-label">Escola</span>
            <strong title={lessonCtx?.school_id || undefined}>{escola}</strong>
          </div>
        </div>
        <div className="rpt-ctx-card">
          <GraduationCap size={16} aria-hidden />
          <div>
            <span className="rpt-ctx-label">Turma</span>
            <strong>{turma}</strong>
          </div>
        </div>
        <div className="rpt-ctx-card">
          <BookOpen size={16} aria-hidden />
          <div>
            <span className="rpt-ctx-label">Disciplina</span>
            <strong>{disciplina}</strong>
          </div>
        </div>
        <div className="rpt-ctx-card">
          <Monitor size={16} aria-hidden />
          <div>
            <span className="rpt-ctx-label">Aula</span>
            <strong>{aulaTitle}</strong>
          </div>
        </div>
        <div className="rpt-ctx-card">
          <Calendar size={16} aria-hidden />
          <div>
            <span className="rpt-ctx-label">Data</span>
            <strong>{dataLabel}</strong>
          </div>
        </div>
      </div>

      <div className={`rpt-status-banner ${sessionActive ? "live" : "ended"}`}>
        <div className="rpt-status-left">
          <Info size={18} aria-hidden />
          <div>
            <strong>
              <span className="dot" aria-hidden />{" "}
              {sessionActive ? "Sessão em andamento" : "Sessão encerrada"}
            </strong>
            <p className="muted">
              {sessionActive
                ? "Os dados são atualizados em tempo real durante a aula."
                : "Relatório disponível com o acumulado desta execução."}
            </p>
          </div>
        </div>
        <div className="rpt-status-metrics">
          <div>
            <span className="rpt-ctx-label">Início da sessão</span>
            <strong>{startClock}</strong>
          </div>
          <div>
            <span className="rpt-ctx-label">Duração atual</span>
            <strong>{fmtDur(durationSec)}</strong>
          </div>
          <div>
            <span className="rpt-ctx-label">Alunos presentes</span>
            <strong>
              {rosterLen > 0 ? `${presentCount} de ${rosterLen}` : presentCount}
            </strong>
          </div>
        </div>
      </div>

      <div className="rpt-kpi-grid">
        <article className="rpt-kpi tone-blue">
          <Users size={18} aria-hidden />
          <span className="rpt-ctx-label">Alunos presentes</span>
          <strong>{presentLabel}</strong>
          <span className="muted">{rosterLen > 0 ? "na turma" : "com registro acumulado"}</span>
        </article>
        <article className="rpt-kpi tone-green">
          <Clock size={18} aria-hidden />
          <span className="rpt-ctx-label">Tempo de presença</span>
          <strong>{fmtDur(presenceTotalSec || durationSec)}</strong>
          <span className="muted">tempo acumulado</span>
        </article>
        <article className="rpt-kpi tone-purple">
          <Eye size={18} aria-hidden />
          <span className="rpt-ctx-label">Observabilidade média</span>
          <strong>
            {report.observable_pct_avg != null ? fmtPct(report.observable_pct_avg) : "—"}
          </strong>
          <span className="muted">da sessão</span>
        </article>
        <article className="rpt-kpi tone-amber">
          <AlertTriangle size={18} aria-hidden />
          <span className="rpt-ctx-label">Períodos inconclusivos</span>
          <strong>{inconclusiveSec > 0 ? fmtDur(inconclusiveSec) : "—"}</strong>
          <span className="muted">
            {inconclusiveSec > 0 && inconclusivePct != null
              ? `${inconclusivePct}% da sessão`
              : inconclusiveSec > 0
                ? "tempo acumulado"
                : "sem acumulado ainda"}
          </span>
        </article>
        <article className="rpt-kpi tone-red">
          <Flag size={18} aria-hidden />
          <span className="rpt-ctx-label">Eventos para revisão</span>
          <strong>{reviewCount}</strong>
          <span className="muted">sinais identificados</span>
        </article>
      </div>

      <div className="rpt-tabs" role="tablist" aria-label="Seções do relatório">
        {SECTIONS.map((s) => (
          <button
            key={s.id}
            type="button"
            role="tab"
            aria-selected={section === s.id}
            className={`rpt-tab ${section === s.id ? "active" : ""}`}
            onClick={() => setSection(s.id)}
          >
            {s.label}
            {s.id === "students" && reportStudents.length > 0 ? (
              <span className="tab-badge">{reportStudents.length}</span>
            ) : null}
          </button>
        ))}
      </div>

      {section === "summary" && (
        <div className="rpt-tab-panel">
          <div className="rpt-grid-2">
            <DistributionBars
              title="Atenção visual ao longo da sessão"
              subtitle="Perfil amostrado durante a observação — diferente do evento “Baixa atenção visual”"
              rows={attentionRows}
            />
            <DistributionBars
              title="Expressão aparente ao longo da sessão"
              subtitle="Sinais visuais estimados — não é diagnóstico"
              rows={expressionRows}
            />
          </div>
          <ReportTimelineCard climateTimeline={report.climate_timeline} />
          <div className="rpt-grid-2">
            <BehavioralSignalsCard categories={classCats} />
            <SessionInsightCard
              presenceSeconds={presenceTotalSec || durationSec}
              observableSeconds={profile.observable_seconds}
              inconclusiveSeconds={inconclusiveSec}
              observablePctAvg={report.observable_pct_avg}
              attentionHigh={Number(profile.attention_high_seconds) || 0}
              attentionLow={Number(profile.attention_low_seconds) || 0}
              eyesSeconds={catSeconds("eyes")}
              faceCoveredSeconds={catSeconds("face_covered")}
              dominantAttentionLabel={predominantAttention(profile)}
              disclaimer={report.disclaimer}
            />
          </div>
          <StudentsBlock
            title="Alunos da aula"
            subtitle="Lista de alunos com resumo dos sinais observados nesta sessão."
            search={search}
            setSearch={(v) => {
              setSearch(v);
              setPage(1);
            }}
            filterPresence={filterPresence}
            setFilterPresence={(v) => {
              setFilterPresence(v);
              setPage(1);
            }}
            pageItems={pageItems}
            expanded={expanded}
            toggle={toggle}
            pageSafe={pageSafe}
            total={total}
            setPage={setPage}
            empty={reportStudents.length === 0}
          />
        </div>
      )}

      {section === "presence" && (
        <div className="rpt-tab-panel panel-soft">
          <SessionAnswers report={report} students={reportStudents} focus="presence" hideTitle />
          <button type="button" className="btn" onClick={() => setSection("students")}>
            Abrir tabela de alunos
          </button>
        </div>
      )}

      {section === "signals" && (
        <div className="rpt-tab-panel">
          <BehavioralSignalsCard categories={classCats} />
          <div className="rpt-grid-2" style={{ marginTop: 16 }}>
            <DistributionBars title="Atenção visual" rows={attentionRows} />
            <article className="rpt-card">
              <SessionAnswers report={report} students={reportStudents} focus="attention" hideTitle />
            </article>
          </div>
        </div>
      )}

      {section === "quality" && (
        <div className="rpt-tab-panel panel-soft">
          <div className="rpt-kpi-grid compact">
            <article className="rpt-kpi">
              <span className="rpt-ctx-label">Pico visível</span>
              <strong>{report.peak_visible ?? "—"}</strong>
            </article>
            <article className="rpt-kpi">
              <span className="rpt-ctx-label">% observável (média)</span>
              <strong>
                {report.observable_pct_avg != null ? fmtPct(report.observable_pct_avg) : "—"}
              </strong>
            </article>
          </div>
          <SessionAnswers report={report} students={reportStudents} focus="quality" hideTitle />
          {report.limitations?.length > 0 && (
            <ul className="limitations">
              {report.limitations.map((l: string, i: number) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {section === "climate" && (
        <div className="rpt-tab-panel panel-soft">
          <p>
            Final da sessão:{" "}
            <strong>{report.climate_label_pt || exprLabel(report.climate)}</strong>
          </p>
          {Object.keys(climateHist).length > 0 ? (
            <ClimateBars distribution={climateHist} dominant={report.climate} />
          ) : (
            <EmptyState
              title="Sem amostras de clima"
              message="Ainda não há amostras suficientes de clima visual nesta sessão."
            />
          )}
          <div style={{ marginTop: 16 }}>
            <DistributionBars title="Expressão aparente" rows={expressionRows} />
          </div>
        </div>
      )}

      {section === "students" && (
        <div className="rpt-tab-panel">
          <StudentsBlock
            title="Detalhe por aluno"
            subtitle="Busca, filtro e expansão sob demanda — pensado para turmas (~30)."
            search={search}
            setSearch={(v) => {
              setSearch(v);
              setPage(1);
            }}
            filterPresence={filterPresence}
            setFilterPresence={(v) => {
              setFilterPresence(v);
              setPage(1);
            }}
            pageItems={pageItems}
            expanded={expanded}
            toggle={toggle}
            pageSafe={pageSafe}
            total={total}
            setPage={setPage}
            empty={pageItems.length === 0}
          />
        </div>
      )}

      <details className="rpt-tech" open={showTech} onToggle={(e) => setShowTech((e.target as HTMLDetailsElement).open)}>
        <summary>Ver detalhes técnicos</summary>
        <dl className="rpt-tech-grid">
          <div>
            <dt>Session ID</dt>
            <dd>{report.session_id || session?.session_id || "—"}</dd>
          </div>
          <div>
            <dt>Modo</dt>
            <dd>{status?.runtime_mode || "—"}</dd>
          </div>
          <div>
            <dt>Lesson occurrence</dt>
            <dd>{lessonCtx?.lesson_occurrence_id || "—"}</dd>
          </div>
          <div>
            <dt>External lesson</dt>
            <dd>{lessonCtx?.external_lesson_id || aulaMeta.externalLessonId || "—"}</dd>
          </div>
          <div>
            <dt>School ID</dt>
            <dd>{lessonCtx?.school_id || "—"}</dd>
          </div>
          <div>
            <dt>Storage</dt>
            <dd>{report.storage || "live_session_memory"}</dd>
          </div>
          <div>
            <dt>Eventos (total / abertos / revisados)</dt>
            <dd>
              {report.events_total ?? 0} / {report.events_open ?? 0} / {report.events_reviewed ?? 0}
            </dd>
          </div>
        </dl>
      </details>
    </section>
  );
}

type StudentsBlockProps = {
  title: string;
  subtitle: string;
  search: string;
  setSearch: (v: string) => void;
  filterPresence: "all" | "present" | "detected";
  setFilterPresence: (v: "all" | "present" | "detected") => void;
  pageItems: any[];
  expanded: string | null;
  toggle: (key: string) => void;
  pageSafe: number;
  total: number;
  setPage: (n: number) => void;
  empty: boolean;
};

function StudentsBlock({
  title,
  subtitle,
  search,
  setSearch,
  filterPresence,
  setFilterPresence,
  pageItems,
  expanded,
  toggle,
  pageSafe,
  total,
  setPage,
  empty,
}: StudentsBlockProps) {
  return (
    <article className="rpt-card students-card">
      <header className="rpt-card-head rpt-card-head-row">
        <div>
          <h3>{title}</h3>
          <p className="muted">{subtitle}</p>
        </div>
        <div className="rpt-table-tools">
          <label className="rpt-search">
            <Search size={16} aria-hidden />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar aluno…"
              aria-label="Buscar aluno"
            />
          </label>
          <select
            className="rpt-filter"
            value={filterPresence}
            onChange={(e) => setFilterPresence(e.target.value as any)}
            aria-label="Filtrar presença"
          >
            <option value="all">Todos</option>
            <option value="present">Presentes</option>
            <option value="detected">Detectados</option>
          </select>
        </div>
      </header>

      {empty ? (
        <EmptyState
          title="Nenhum aluno"
          message="Nenhum aluno corresponde aos filtros ou ainda não há acumulado."
        />
      ) : (
        <div className="rpt-table-wrap">
          <table className="rpt-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Aluno</th>
                <th>Presença</th>
                <th>Tempo</th>
                <th>Atenção predominante</th>
                <th>Expressão predominante</th>
                <th>Observabilidade</th>
                <th>Ações</th>
              </tr>
            </thead>
            <tbody>
              {pageItems.map((s: any, idx: number) => {
                const rowKey = s.person_key || s.student_id || s.track_id || s.full_name;
                const isOpen = expanded === rowKey;
                const profile = s.observation_profile || {};
                const attn = predominantAttention(profile);
                const expr = predominantExpression(profile);
                const sub = [shortId(s.student_id), shortId(s.external_student_id || s.edge_student_key)]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <Fragment key={rowKey}>
                    <tr className={isOpen ? "expanded" : undefined}>
                      <td>{(pageSafe - 1) * PAGE_SIZE + idx + 1}</td>
                      <td>
                        <div className="rpt-student-cell">
                          <span className="rpt-avatar" aria-hidden>
                            {(s.full_name || "?").slice(0, 1).toUpperCase()}
                          </span>
                          <div>
                            <strong>{s.full_name || "Sem nome"}</strong>
                            {sub ? <span className="muted">{sub}</span> : null}
                          </div>
                        </div>
                      </td>
                      <td>
                        <span className={`pill ${s.student_id ? "good" : "muted"}`}>
                          {s.student_id ? "Presente" : "Detectado"}
                        </span>
                      </td>
                      <td>{fmtDur(s.presence_seconds)}</td>
                      <td>
                        <span className={`pill ${attn === "Alta" ? "good" : attn === "Baixa" ? "danger" : "warn"}`}>
                          {attn === "sem predominância clara" ? "—" : attn}
                        </span>
                      </td>
                      <td>
                        <span className={`pill ${expr === "Positiva" ? "good" : expr === "Negativa" ? "danger" : "info"}`}>
                          {expr === "sem predominância clara" ? "—" : expr}
                        </span>
                      </td>
                      <td>
                        <span className="pill info">
                          {s.observable_pct != null ? fmtPct(s.observable_pct) : "—"}
                        </span>
                      </td>
                      <td>
                        <button type="button" className="linkish rpt-detail-btn" onClick={() => toggle(rowKey)}>
                          {isOpen ? "Ocultar" : "Ver detalhes"}
                          {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        </button>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="rpt-row-detail">
                        <td colSpan={8}>
                          <StudentRowExpand student={s} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Pagination page={pageSafe} pageSize={PAGE_SIZE} total={total} onPage={setPage} />
    </article>
  );
}
