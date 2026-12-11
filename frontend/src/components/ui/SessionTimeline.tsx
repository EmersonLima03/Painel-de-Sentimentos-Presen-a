import { eventTypePt, fmtDur } from "../../labels";
import { SessionTimelineChart } from "../SessionTimelineChart";

type Props = {
  climateTimeline?: any[];
  sessionTimeline?: any[];
  events?: any[];
  /** Fase 1: prioriza lista pedagógica de eventos, não o gráfico de % observável. */
  preferEvents?: boolean;
  /** Limite de itens exibidos (após agrupar). Default 30. */
  maxEvents?: number;
  /** Agrupa rajadas do mesmo tipo/aluno consecutivas. */
  groupBursts?: boolean;
};

type DisplayEvent = {
  key: string;
  when: string;
  name: string;
  label: string;
  closed: boolean;
  duration: number | null;
  count: number;
};

function formatEventWhen(ev: any): string {
  const ts = ev.opened_at ?? ev.started_at ?? ev.t ?? ev.updated_at;
  if (ts == null) return "";
  if (typeof ts === "number" && ts < 1e12 && ts < 86400 * 7) {
    return `t=${Math.round(ts)}s`;
  }
  const n = Number(ts);
  if (!Number.isFinite(n)) return "";
  const ms = n > 1e12 ? n : n * 1000;
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

function displayName(ev: any): string {
  const raw = String(ev.full_name || "").trim();
  if (raw) return raw;
  const sid = String(ev.student_id || "").trim();
  if (!sid) return "";
  // Evita IDs curtos técnicos (p01) na UI pedagógica
  if (/^p\d+$/i.test(sid) || sid.length <= 3) return "";
  return sid;
}

function collectLessonEvents(
  sessionTimeline: any[] | undefined,
  events: any[] | undefined
): any[] {
  const fromSession = (sessionTimeline || []).filter(
    (e) => e?.type === "event_opened" || e?.event_type || e?.lifecycle === "opened"
  );
  const fromEvents = events || [];
  const merged = [...fromEvents, ...fromSession];
  const seen = new Set<string>();
  const out: any[] = [];
  for (const e of merged) {
    const id = String(e.event_id || e.id || `${e.event_type}:${e.opened_at || e.t}:${e.student_id || ""}`);
    if (seen.has(id)) continue;
    seen.add(id);
    out.push(e);
  }
  out.sort((a, b) => {
    const ta = Number(a.opened_at ?? a.started_at ?? a.t ?? 0);
    const tb = Number(b.opened_at ?? b.started_at ?? b.t ?? 0);
    return ta - tb;
  });
  return out;
}

function toDisplayEvents(raw: any[], groupBursts: boolean, maxEvents: number): DisplayEvent[] {
  const items: DisplayEvent[] = [];
  for (const e of raw) {
    const when = formatEventWhen(e);
    const name = displayName(e);
    const label = eventTypePt(e.event_type || e.label || e.type);
    const life = String(e.lifecycle || "").toLowerCase();
    const closed = life === "closed" || e.ended_at != null || e.closed_at != null;
    const duration =
      e.duration_seconds != null && Number.isFinite(Number(e.duration_seconds))
        ? Number(e.duration_seconds)
        : null;
    const burstKey = `${name}|${label}`;
    const prev = items[items.length - 1];
    if (groupBursts && prev && `${prev.name}|${prev.label}` === burstKey) {
      prev.count += 1;
      if (duration != null) {
        prev.duration = (prev.duration || 0) + duration;
      }
      if (when) prev.when = when;
      prev.closed = closed;
      continue;
    }
    items.push({
      key: String(e.event_id || `${burstKey}:${when}:${items.length}`),
      when,
      name,
      label,
      closed,
      duration,
      count: 1,
    });
  }
  return items.slice(-maxEvents);
}

/** Usa climate_timeline quando disponível; senão timeline de sessão; senão empty. */
export function SessionTimeline({
  climateTimeline,
  sessionTimeline,
  events,
  preferEvents,
  maxEvents = 30,
  groupBursts = false,
}: Props) {
  const lessonEvents = collectLessonEvents(sessionTimeline, events);
  const display = toDisplayEvents(lessonEvents, groupBursts, maxEvents);

  if (preferEvents) {
    if (display.length > 0) {
      return (
        <div className="session-timeline-wrap">
          <ul className="timeline-event-list lesson-events">
            {display.map((e) => (
              <li key={e.key}>
                {e.when && <span className="tle-when">{e.when}</span>}
                <span className="tle-body">
                  {e.name ? `${e.name} — ` : ""}
                  {e.label}
                  {e.count > 1 ? ` · ${e.count}×` : ""}
                  {e.closed ? " · encerrado" : ""}
                  {e.duration != null ? ` · ${fmtDur(e.duration)}` : ""}
                </span>
              </li>
            ))}
          </ul>
          {(climateTimeline || []).length > 0 && (
            <details className="timeline-quality-details">
              <summary className="muted">Qualidade ao longo do tempo</summary>
              <SessionTimelineChart timeline={climateTimeline || []} title="" />
            </details>
          )}
        </div>
      );
    }
    return (
      <p className="muted">
        Ainda não há ocorrências nesta sessão. Sinais aparecem aqui conforme a aula avança.
      </p>
    );
  }

  const climate = climateTimeline || [];
  if (climate.length > 0) {
    return (
      <div className="session-timeline-wrap">
        <SessionTimelineChart timeline={climate} title="Linha do tempo da sessão" />
        <div className="timeline-legend muted">
          <span>Barras = % observável ao longo do tempo</span>
        </div>
      </div>
    );
  }

  if (display.length > 0) {
    return (
      <div className="session-timeline-wrap">
        <p className="panel-sub">Eventos registrados nesta sessão</p>
        <ul className="timeline-event-list">
          {display.slice(-20).map((e) => (
            <li key={e.key}>
              <span>
                {e.name ? `${e.name} — ` : ""}
                {e.label}
                {e.count > 1 ? ` · ${e.count}×` : ""}
              </span>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <p className="muted">Ainda sem pontos suficientes para a linha do tempo desta sessão.</p>
  );
}
