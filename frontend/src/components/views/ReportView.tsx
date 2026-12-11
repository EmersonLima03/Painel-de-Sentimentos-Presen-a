import { Fragment, useMemo, useState } from "react";
import { ClimateBars } from "../ClimateBars";
import { SessionAnswers } from "../SessionAnswers";
import { StudentRowExpand } from "../StudentRowExpand";
import { MetricCard } from "../ui/MetricCard";
import { FilterBar } from "../ui/FilterBar";
import { Pagination } from "../ui/Pagination";
import { SectionHeader } from "../ui/SectionHeader";
import { EmptyState } from "../ui/EmptyState";
import { PageHeader } from "../layout/PageHeader";
import { SessionTimeline } from "../ui/SessionTimeline";
import { countReviewEvents } from "../../utils/events";
import { exprLabel, fmtDur, fmtPct } from "../../labels";

type Props = {
  report: any;
  summary: any;
  students: any[];
  events: any[];
  tracks: any[];
  status: any;
  timeline: any[];
};

type SectionId = "summary" | "presence" | "signals" | "quality" | "climate" | "students";

const SECTIONS: { id: SectionId; label: string; hint: string }[] = [
  { id: "summary", label: "Resumo", hint: "Visão geral da aula" },
  { id: "presence", label: "Presença", hint: "Quem e por quanto tempo" },
  { id: "signals", label: "Sinais visuais", hint: "Celular, olhos, atenção…" },
  { id: "quality", label: "Qualidade", hint: "O que a câmera observou" },
  { id: "climate", label: "Clima aparente", hint: "Expressão agregada" },
  { id: "students", label: "Por aluno", hint: "Detalhe por pessoa" },
];

const PAGE_SIZE = 12;

type Category = {
  category_id: string;
  label_pt: string;
  total_seconds: number;
  occurrence_count?: number;
};

const CATEGORY_ORDER = ["phone", "eyes", "head_down", "face_covered", "low_attention"];

function topCategories(report: any): Category[] {
  const raw = (report?.time_by_category || report?.class_summary?.time_by_category || []) as Category[];
  const map = new Map(raw.map((c) => [c.category_id, c]));
  return CATEGORY_ORDER.map((id) => map.get(id))
    .filter((c): c is Category => Boolean(c) && Number(c!.total_seconds) > 0)
    .slice(0, 5);
}

export function ReportView({ report, summary: _summary, students, events, tracks, status, timeline }: Props) {
  const [section, setSection] = useState<SectionId>("summary");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [sortKey, setSortKey] = useState<"name" | "presence" | "observable">("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const reportStudents = report?.students?.length ? report.students : students || [];
  const climateHist = report?.climate_history || {};
  const identified = reportStudents.filter((s: any) => s.student_id);

  const reviewCount = countReviewEvents({
    tracks,
    events,
    reportEventsOpen: report?.events_open,
    kpiActiveEvents: status?.kpis?.active_events,
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = [...reportStudents];
    if (q) {
      list = list.filter((s) => String(s.full_name || s.student_id || "").toLowerCase().includes(q));
    }
    list.sort((a, b) => {
      if (sortKey === "name") {
        const av = String(a.full_name || "");
        const bv = String(b.full_name || "");
        return sortDir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      }
      const av = sortKey === "presence" ? Number(a.presence_seconds) || 0 : Number(a.observable_pct) || 0;
      const bv = sortKey === "presence" ? Number(b.presence_seconds) || 0 : Number(b.observable_pct) || 0;
      return sortDir === "asc" ? av - bv : bv - av;
    });
    return list;
  }, [reportStudents, search, sortKey, sortDir]);

  const total = filtered.length;
  const pageSafe = Math.min(page, Math.max(1, Math.ceil(total / PAGE_SIZE) || 1));
  const pageItems = filtered.slice((pageSafe - 1) * PAGE_SIZE, pageSafe * PAGE_SIZE);

  const toggle = (key: string) => setExpanded((prev) => (prev === key ? null : key));
  const toggleSort = (key: typeof sortKey) => {
    if (sortKey === key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  if (!report) {
    return (
      <section>
        <PageHeader
          title="Relatório da sessão"
          subtitle="Resumo da aula em andamento"
        />
        <EmptyState
          title="Aguardando dados da sessão"
          message="Ainda não há dados nesta sessão. Deixe a câmera rodar alguns minutos."
        />
      </section>
    );
  }

  const obsProfile = report.observation_profile || {};
  const inconclusiveHint =
    obsProfile.inconclusive_pct != null
      ? fmtPct(obsProfile.inconclusive_pct)
      : obsProfile.inconclusive_periods != null
        ? String(obsProfile.inconclusive_periods)
        : null;

  const activeHint = SECTIONS.find((s) => s.id === section)?.hint;
  const cats = topCategories(report);
  const climateLabel = report.climate_label_pt || exprLabel(report.climate);
  const hasTimeline = (report.climate_timeline || []).length > 0;
  const clockDur = Number(report.duration_seconds) || 0;

  return (
    <section className="report-view">
      <PageHeader
        title="Relatório da sessão"
        subtitle="Resumo da aula — sem diagnóstico nem ranking"
        runtimeMode={status?.runtime_mode}
        sessionId={report.session_id}
        hideTechMeta
      />

      <div className="metric-row metric-row-report">
        <MetricCard
          label="Duração desta execução"
          value={fmtDur(report.duration_seconds)}
          sub="Relógio desta sessão no painel"
        />
        <MetricCard
          label="Presentes"
          value={report.students_count ?? identified.length}
          sub="Com registro acumulado"
        />
        <MetricCard
          label="Leitura média da câmera"
          value={report.observable_pct_avg != null ? fmtPct(report.observable_pct_avg) : "—"}
          sub="Quanto a câmera conseguiu observar"
        />
        {inconclusiveHint != null && (
          <MetricCard label="Períodos inconclusivos" value={inconclusiveHint} />
        )}
        <MetricCard
          label="Para revisão"
          value={reviewCount}
          tone={reviewCount > 0 ? "warn" : "default"}
        />
      </div>

      <div className="section-tabs report-tabs" role="tablist" aria-label="Seções do relatório">
        {SECTIONS.map((s) => (
          <button
            key={s.id}
            type="button"
            role="tab"
            aria-selected={section === s.id}
            title={s.hint}
            className={`section-tab ${section === s.id ? "active" : ""}`}
            onClick={() => setSection(s.id)}
          >
            <span className="section-tab-label">{s.label}</span>
            {s.id === "students" && reportStudents.length > 0 && (
              <span className="tab-badge">{reportStudents.length}</span>
            )}
          </button>
        ))}
      </div>
      {activeHint && <p className="report-tab-hint muted">{activeHint}</p>}

      {section === "summary" && (
        <div className="report-tab-panel report-summary-slim">
          <div className="panel">
            <SectionHeader
              title="Linha do tempo da aula"
              subtitle="Como a leitura da câmera evoluiu"
            />
            {hasTimeline ? (
              <SessionTimeline climateTimeline={report.climate_timeline} sessionTimeline={timeline} />
            ) : (
              <EmptyState
                title="Ainda sem pontos nesta sessão"
                message={
                  clockDur < 60
                    ? "A linha do tempo aparece após alguns minutos de aula."
                    : "Aguardando amostras suficientes para o gráfico."
                }
              />
            )}
          </div>

          <div className="panel" style={{ marginTop: 12 }}>
            <SectionHeader
              title="Principais sinais da turma"
              subtitle="Tempos acumulados na sessão"
              actions={
                <button type="button" className="btn" onClick={() => setSection("signals")}>
                  Ver sinais
                </button>
              }
            />
            {cats.length === 0 ? (
              <p className="muted">Ainda sem sinais agregados nesta sessão.</p>
            ) : (
              <ul className="category-totals summary-cats">
                {cats.map((c) => (
                  <li key={c.category_id}>
                    <strong>{c.label_pt}</strong>
                    <span>{fmtDur(c.total_seconds)}</span>
                    {c.occurrence_count && c.occurrence_count > 1 ? (
                      <span className="muted"> · {c.occurrence_count} episódios</span>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
            {climateLabel && (
              <p className="summary-climate-line">
                Clima aparente da turma: <strong>{climateLabel}</strong>
              </p>
            )}
            <div className="summary-cta-row">
              <button type="button" className="btn" onClick={() => setSection("presence")}>
                Presença
              </button>
              <button type="button" className="btn primary" onClick={() => setSection("students")}>
                Ver por aluno ({reportStudents.length})
              </button>
            </div>
          </div>
        </div>
      )}

      {section === "presence" && (
        <div className="panel report-tab-panel">
          <SectionHeader
            title="Presença na aula"
            subtitle="Presente ≠ visível no momento. Lista completa na aba Por aluno."
            actions={
              <button type="button" className="btn" onClick={() => setSection("students")}>
                Abrir tabela de alunos
              </button>
            }
          />
          <SessionAnswers report={report} students={reportStudents} focus="presence" hideTitle />
        </div>
      )}

      {section === "signals" && (
        <div className="panel report-tab-panel">
          <SectionHeader
            title="Sinais visuais observados"
            subtitle="Sinais estimados a partir da imagem — não são prova de conduta."
          />
          <SessionAnswers report={report} students={reportStudents} focus="signals" hideTitle />
          <div style={{ marginTop: 16 }}>
            <SessionAnswers report={report} students={reportStudents} focus="attention" hideTitle />
          </div>
        </div>
      )}

      {section === "quality" && (
        <div className="panel report-tab-panel">
          <SectionHeader
            title="Qualidade dos dados"
            subtitle="O que a câmera conseguiu observar bem"
          />
          <div className="report-quality-kpis">
            <p>
              Pico visível: <strong>{report.peak_visible ?? "—"}</strong>
            </p>
            <p>
              Leitura média:{" "}
              <strong>
                {report.observable_pct_avg != null ? fmtPct(report.observable_pct_avg) : "—"}
              </strong>
            </p>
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
        <div className="panel report-tab-panel">
          <SectionHeader
            title="Expressões aparentes"
            subtitle="Estimativa agregada — não é diagnóstico emocional"
          />
          <p>
            Final da sessão:{" "}
            <strong>{climateLabel}</strong>
          </p>
          {Object.keys(climateHist).length > 0 ? (
            <ClimateBars distribution={climateHist} dominant={report.climate} />
          ) : (
            <EmptyState
              title="Sem amostras de clima"
              message="Ainda não há amostras suficientes nesta sessão."
            />
          )}
          <div style={{ marginTop: 16 }}>
            <SessionAnswers report={report} students={reportStudents} focus="expression" hideTitle />
          </div>
        </div>
      )}

      {section === "students" && (
        <div className="panel report-tab-panel">
          <SectionHeader
            title="Detalhe por aluno"
            subtitle={`Turma nesta sessão: ${reportStudents.length} — busca, ordenação e expansão`}
          />
          <FilterBar
            search={search}
            onSearch={(v) => {
              setSearch(v);
              setPage(1);
            }}
            filters={[]}
            activeFilter=""
            onFilter={() => {}}
            searchPlaceholder="Buscar aluno por nome…"
          />
          <div className="sort-row muted">
            Ordenar:
            <button type="button" className="btn ghost" onClick={() => toggleSort("name")}>
              Nome {sortKey === "name" ? (sortDir === "asc" ? "↑" : "↓") : ""}
            </button>
            <button type="button" className="btn ghost" onClick={() => toggleSort("presence")}>
              Tempo presente {sortKey === "presence" ? (sortDir === "asc" ? "↑" : "↓") : ""}
            </button>
            <button type="button" className="btn ghost" onClick={() => toggleSort("observable")}>
              Leitura {sortKey === "observable" ? (sortDir === "asc" ? "↑" : "↓") : ""}
            </button>
          </div>
          {pageItems.length === 0 ? (
            <EmptyState
              title="Nenhum aluno"
              message="Nenhum aluno corresponde aos filtros ou ainda não há acumulado."
            />
          ) : (
            <div className="report-table-wrap">
              <table className="report-table compact">
                <thead>
                  <tr>
                    <th aria-label="Expandir" />
                    <th>Nome</th>
                    <th>Presença</th>
                    <th>Tempo presente</th>
                    <th>Leitura</th>
                    <th>Observação</th>
                  </tr>
                </thead>
                <tbody>
                  {pageItems.map((s: any) => {
                    const rowKey = s.person_key || s.student_id || s.track_id || s.full_name;
                    const isOpen = expanded === rowKey;
                    return (
                      <Fragment key={rowKey}>
                        <tr
                          className={`report-row ${isOpen ? "expanded" : ""}`}
                          onClick={() => toggle(rowKey)}
                        >
                          <td className="expand-cell">{isOpen ? "▾" : "▸"}</td>
                          <td>{s.full_name}</td>
                          <td>{s.student_id ? "Presente" : "Detectado"}</td>
                          <td>{fmtDur(s.presence_seconds)}</td>
                          <td>{s.observable_pct != null ? fmtPct(s.observable_pct) : "—"}</td>
                          <td className="muted">{s.observability_note_pt || "—"}</td>
                        </tr>
                        {isOpen && (
                          <tr className="report-row-detail">
                            <td colSpan={6}>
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
          <p className="muted answers-hint">
            Mostrando {pageItems.length} de {total} · clique em ▸ para sinais daquele aluno.
          </p>
        </div>
      )}

      {status?.runtime_mode === "demo" && (
        <p className="muted export-hint">
          Exportação CSV (modo demonstração)
          <button
            type="button"
            className="btn"
            onClick={() => window.open("/api/v1/demo/report.csv", "_blank")}
          >
            Exportar CSV
          </button>
        </p>
      )}
    </section>
  );
}
