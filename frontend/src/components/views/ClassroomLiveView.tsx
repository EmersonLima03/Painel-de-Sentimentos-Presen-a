import { useMemo, useState } from "react";
import { PageHeader } from "../layout/PageHeader";
import { SectionHeader } from "../ui/SectionHeader";
import { EmptyState } from "../ui/EmptyState";
import { StudentStatusBadge, deriveStudentStatus } from "../ui/StudentCompactCard";
import { trackHasAttentionNow } from "../../utils/events";
import {
  attnStatePt,
  eventTypePt,
  exprLabel,
  fmtDur,
  phoneStatePt,
} from "../../labels";
import type { WsState } from "../../types";

type Props = {
  tracks: any[];
  events: any[];
  status: any;
  wsState: WsState;
  onOpenLive: () => void;
  onOpenReport: () => void;
};

function phoneRaw(track: any): string | undefined {
  const p = track.phone;
  if (!p) return undefined;
  if (typeof p === "string") return p;
  return p.state || p.label;
}

function primarySignal(track: any): string {
  const active = (track.active_events || track.alert_events || []) as any[];
  if (active.length > 0) {
    const ev = active[0];
    const dur = ev.duration_seconds != null ? ` · ${fmtDur(ev.duration_seconds)}` : "";
    return `${eventTypePt(ev.event_type)}${dur}`;
  }
  if (track.alert_type) return eventTypePt(track.alert_type);
  const phone = phoneStatePt(phoneRaw(track));
  if (phone.includes("celular") && !phone.includes("sem sinal")) return phone;
  const expr =
    track.expression_window || track.dominant_expression || track.expression_display_pt;
  const exprKey =
    typeof expr === "string" && expr.includes(" ")
      ? track.expression_window || track.dominant_expression
      : expr;
  const attn = track.attention_state || track.dominant_attention;
  return `${attnStatePt(attn).replace(/^Atenção:\s*/i, "")} · ${exprLabel(String(exprKey || ""))}`;
}

/**
 * Tela de validação multi-pessoa: vídeo com overlay + grade por aluno.
 * Pensada para gravar sala + tela (não substitui /debug/vision para engenharia).
 */
export function ClassroomLiveView({
  tracks,
  status,
  wsState,
  onOpenLive,
  onOpenReport,
}: Props) {
  const [camOn, setCamOn] = useState(true);
  const cameraId = status?.cameras?.[0]?.camera_id || "cam-web";

  const sorted = useMemo(() => {
    const list = [...(tracks || [])];
    list.sort((a, b) => {
      const aa = trackHasAttentionNow(a) ? 0 : 1;
      const ba = trackHasAttentionNow(b) ? 0 : 1;
      if (aa !== ba) return aa - ba;
      return String(a.full_name || "").localeCompare(String(b.full_name || ""), "pt-BR");
    });
    return list;
  }, [tracks]);

  const named = sorted.filter((t) => t.full_name || t.student_id).length;

  return (
    <section className="classroom-live-view">
      <PageHeader
        title="Sala ao vivo"
        subtitle="Validação multi-pessoa — vídeo com nomes e sinais por aluno"
        wsState={wsState}
        showLive
        hideTechMeta
        hideDisclaimer
      />

      <div className="classroom-toolbar">
        <span className="muted">
          Na tela: <strong>{sorted.length}</strong>
          {named > 0 ? ` · Identificados: ${named}` : ""}
        </span>
        <div className="classroom-toolbar-actions">
          <button type="button" className="btn" onClick={() => setCamOn((v) => !v)}>
            {camOn ? "Ocultar vídeo" : "Mostrar vídeo"}
          </button>
          <button type="button" className="btn" onClick={onOpenLive}>
            Painel da aula
          </button>
          <button type="button" className="btn primary" onClick={onOpenReport}>
            Relatório
          </button>
        </div>
      </div>

      <div className="classroom-split">
        <div className="classroom-video-col panel">
          <SectionHeader
            title="Câmera da sala"
            subtitle="Overlay com rostos — use para gravar junto com as pessoas"
          />
          {camOn ? (
            <img
              className="classroom-mjpeg"
              src={`/debug/mjpeg?camera_id=${encodeURIComponent(cameraId)}&overlay=1&fps=10`}
              alt="Sala ao vivo com overlay"
            />
          ) : (
            <EmptyState
              title="Vídeo oculto"
              message="Mostre o vídeo para validar os rostos na gravação."
            />
          )}
        </div>

        <aside className="classroom-roster-col panel">
          <SectionHeader
            title="Alunos na sala"
            subtitle="Quem está identificado e o sinal atual"
          />
          {sorted.length === 0 ? (
            <EmptyState
              title="Ninguém na cena ainda"
              message="Enquadre o grupo perto da câmera. Os cards aparecem ao reconhecer."
            />
          ) : (
            <ul className="classroom-roster">
              {sorted.map((tr) => {
                const key = String(tr.student_id || tr.person_track_id || tr.track_id || "");
                const name = tr.full_name || tr.student_id || "Pessoa";
                const status = deriveStudentStatus(tr);
                const attention = trackHasAttentionNow(tr);
                return (
                  <li
                    key={key || name}
                    className={`classroom-roster-item ${attention ? "has-alert" : ""}`}
                  >
                    <div className="classroom-roster-head">
                      <strong>{name}</strong>
                      <StudentStatusBadge status={status} />
                    </div>
                    <p className={`classroom-roster-signal ${attention ? "warn" : "muted"}`}>
                      {primarySignal(tr)}
                    </p>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>
      </div>
    </section>
  );
}
