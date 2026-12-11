import { fmtDur } from "../labels";
import {
  DERIVED_CATEGORY_ORDER,
  OBSERVED_CATEGORY_ORDER,
  pedagogicalCategoryLabel,
  pedagogicalEventLabel,
  type CategoryId,
} from "../pedagogicalSignals";

type Category = {
  category_id: string;
  label_pt: string;
  total_seconds: number;
  occurrence_count?: number;
  disclaimer_pt?: string;
};

type Signal = {
  signal_key: string;
  label_pt: string;
  total_seconds: number;
  occurrence_count: number;
  disclaimer_pt: string;
};

type Student = {
  person_key?: string;
  student_id?: string;
  full_name?: string;
  presence_seconds?: number;
  observable_pct?: number;
  observability_note_pt?: string;
  attention_label_pt?: string;
  expression_label_pt?: string;
  insufficient_data?: boolean;
  time_by_category?: Category[];
  observation_profile?: Record<string, number>;
  signals?: Signal[];
};

type Props = {
  student: Student;
};

const CATEGORY_ORDER: CategoryId[] = [...OBSERVED_CATEGORY_ORDER, ...DERIVED_CATEGORY_ORDER];

/** event_types já cobertos pela categoria — não reexibir no detalhe pedagógico. */
const CATEGORY_KEYS: Record<string, string[]> = {
  phone: ["possible_phone_interaction", "probable_phone_interaction"],
  eyes: ["possible_drowsiness", "probable_drowsiness"],
  head_down: ["head_down_persistent"],
  face_covered: ["face_occluded_persistent"],
  low_attention: ["low_visual_attention"],
};

export function StudentRowExpand({ student }: Props) {
  const catMap = new Map((student.time_by_category || []).map((c) => [c.category_id, c]));
  const categories = CATEGORY_ORDER.map((id) => catMap.get(id)).filter(Boolean) as Category[];
  const coveredKeys = new Set(Object.values(CATEGORY_KEYS).flat());
  const profile = student.observation_profile || {};

  // Só mostra detalhe de episódio se houver nuance (ex.: possible vs probable) com tempos distintos
  const nuanceSignals = (student.signals || []).filter((sig) => {
    if (!coveredKeys.has(sig.signal_key)) return true;
    // phone/eyes: mostrar breakdown só se ambos níveis tiverem tempo
    if (sig.signal_key.includes("phone") || sig.signal_key.includes("drowsiness")) {
      const family = (student.signals || []).filter(
        (s) =>
          (sig.signal_key.includes("phone") && s.signal_key.includes("phone")) ||
          (sig.signal_key.includes("drowsiness") && s.signal_key.includes("drowsiness"))
      );
      const withTime = family.filter((s) => Number(s.total_seconds) > 0);
      return withTime.length > 1;
    }
    // face / head / low_attention: já estão na categoria — não duplicar
    return false;
  });

  const observedCats = categories.filter((c) => OBSERVED_CATEGORY_ORDER.includes(c.category_id as CategoryId));
  const derivedCats = categories.filter((c) => DERIVED_CATEGORY_ORDER.includes(c.category_id as CategoryId));

  return (
    <div className="student-expand">
      <div className="expand-summary">
        <div>
          <span className="expand-label">Atenção</span>
          <strong>{student.attention_label_pt || "—"}</strong>
        </div>
        <div>
          <span className="expand-label">Expressão aparente</span>
          <strong>{student.expression_label_pt || "—"}</strong>
        </div>
        <div>
          <span className="expand-label">Tempo presente</span>
          <strong>{fmtDur(student.presence_seconds)}</strong>
        </div>
      </div>

      <div>
        <h3 className="expand-h3">Sinais visuais observados</h3>
        <ul className="category-totals">
          {observedCats.map((c) => (
            <li key={c.category_id} className={c.total_seconds > 0 ? "" : "zero"}>
              <strong>{pedagogicalCategoryLabel(c.category_id, c.label_pt)}</strong>
              <span>{c.total_seconds > 0 ? fmtDur(c.total_seconds) : "Não observado"}</span>
            </li>
          ))}
          {observedCats.length === 0 && <li className="muted">Sem categorias agregadas ainda.</li>}
        </ul>
      </div>

      <div>
        <h3 className="expand-h3">Indicadores derivados</h3>
        <ul className="category-totals">
          {derivedCats.map((c) => (
            <li key={c.category_id} className={c.total_seconds > 0 ? "" : "zero"}>
              <strong>{pedagogicalCategoryLabel(c.category_id, c.label_pt)}</strong>
              <span>{c.total_seconds > 0 ? fmtDur(c.total_seconds) : "Não observado"}</span>
            </li>
          ))}
        </ul>
        <p className="muted answers-hint">
          Baixa atenção visual é um indicador temporal — não um detector separado de olhos, celular ou
          cabeça.
        </p>
      </div>

      <div>
        <h3 className="expand-h3">Atenção durante a observação (perfil)</h3>
        <p className="muted answers-hint">
          Tempo em que o estado de atenção foi classificado como alto/moderado/baixo durante a
          amostragem — métrica diferente do evento “Baixa atenção visual”.
        </p>
        <ul className="category-totals compact">
          <li>
            <strong>Atenção alta</strong>
            <span>{fmtDur(profile.attention_high_seconds)}</span>
          </li>
          <li>
            <strong>Atenção moderada</strong>
            <span>{fmtDur(profile.attention_moderate_seconds)}</span>
          </li>
          <li>
            <strong>Atenção baixa (estado amostrado)</strong>
            <span>{fmtDur(profile.attention_low_seconds)}</span>
          </li>
          <li>
            <strong>Observável</strong>
            <span>{fmtDur(profile.observable_seconds)}</span>
          </li>
          <li>
            <strong>Inconclusivo</strong>
            <span>{fmtDur(profile.inconclusive_seconds)}</span>
          </li>
        </ul>
      </div>

      {nuanceSignals.length > 0 && (
        <div>
          <h3 className="expand-h3">Detalhe de níveis (possível / prolongado)</h3>
          <ul className="signal-list">
            {nuanceSignals.map((sig) => (
              <li key={sig.signal_key} className="signal-item">
                <div className="signal-head">
                  <strong>{pedagogicalEventLabel(sig.signal_key, sig.label_pt)}</strong>
                  <span>
                    {fmtDur(sig.total_seconds)}
                    {sig.occurrence_count > 1 ? ` · ${sig.occurrence_count} ocorrências` : ""}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export type { Student };
