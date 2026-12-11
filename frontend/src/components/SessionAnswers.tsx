import { fmtDur, fmtPct } from "../labels";
import {
  DERIVED_CATEGORY_ORDER,
  OBSERVED_CATEGORY_ORDER,
  pedagogicalCategoryLabel,
  type CategoryId,
} from "../pedagogicalSignals";

type Category = {
  category_id: string;
  label_pt: string;
  total_seconds: number;
  occurrence_count?: number;
  disclaimer_pt?: string;
};

export type SessionAnswersFocus =
  | "all"
  | "presence"
  | "signals"
  | "attention"
  | "expression"
  | "quality";

type Props = {
  report: any;
  students: any[];
  focus?: SessionAnswersFocus;
  hideTitle?: boolean;
};

function show(focus: SessionAnswersFocus, block: SessionAnswersFocus | "all"): boolean {
  return focus === "all" || focus === block;
}

function pickCats(cats: Category[], order: CategoryId[]) {
  const map = new Map(cats.map((c) => [c.category_id, c]));
  return order.map((id) => map.get(id)).filter(Boolean) as Category[];
}

export function SessionAnswers({ report, students, focus = "all", hideTitle }: Props) {
  const list = report?.students?.length ? report.students : students || [];
  const identified = list.filter((s: any) => s.student_id);
  const lowObs = list.filter((s: any) => s.observability_note_pt);
  const allCats: Category[] =
    report?.time_by_category || report?.class_summary?.time_by_category || [];
  const observedCats = pickCats(allCats, OBSERVED_CATEGORY_ORDER);
  const derivedCats = pickCats(allCats, DERIVED_CATEGORY_ORDER);
  const profile = report?.observation_profile || report?.class_summary?.observation_profile || {};

  const who =
    identified.length > 0
      ? identified.map((s: any) => s.full_name).join(", ")
      : list.length > 0
        ? `${list.length} pessoa(s) no enquadramento (ainda sem identificação confirmada)`
        : "Ninguém acumulado nesta sessão ainda — deixe a câmera rodar alguns minutos.";

  const howLong =
    list.length === 0
      ? "Sem dados de presença ainda."
      : list
          .slice(0, focus === "presence" ? 40 : 8)
          .map((s: any) => `${s.full_name}: ${fmtDur(s.presence_seconds)}`)
          .join(" · ") +
        (list.length > (focus === "presence" ? 40 : 8)
          ? ` · … (+${list.length - (focus === "presence" ? 40 : 8)} na aba Por aluno)`
          : "");

  const attention =
    report?.attention_label_pt ||
    "Atenção da turma ainda inconclusiva — precisa de mais tempo observável.";

  const expressionHint =
    report?.expression_label_pt ||
    report?.class_summary?.expression_label_pt ||
    "Expressão aparente agregada ainda sem amostra conclusiva suficiente.";

  const climate =
    report?.climate_label_pt || "Clima aparente ainda sem amostra suficiente.";

  const obsNote =
    lowObs.length > 0
      ? lowObs.map((s: any) => `${s.full_name}: ${s.observability_note_pt}`).join(" ")
      : report?.observable_pct_avg != null
        ? `Média de observabilidade da sessão: ${fmtPct(report.observable_pct_avg)}.`
        : "Sem média de observabilidade ainda.";

  const renderCatList = (cats: Category[]) => (
    <ul className="category-totals">
      {cats.length === 0 && <li className="muted">Aguardando agregação…</li>}
      {cats.map((c) => (
        <li key={c.category_id} className={c.total_seconds > 0 ? "" : "zero"}>
          <strong>{pedagogicalCategoryLabel(c.category_id, c.label_pt)}</strong>
          <span>{c.total_seconds > 0 ? fmtDur(c.total_seconds) : "Não observado"}</span>
          {c.occurrence_count && c.occurrence_count > 1 ? (
            <span className="muted"> · {c.occurrence_count} episódios</span>
          ) : null}
        </li>
      ))}
    </ul>
  );

  return (
    <div className={`answers-panel ${hideTitle ? "embedded" : "panel"}`}>
      {!hideTitle && (
        <>
          <h2>Respostas da aula</h2>
          <p className="panel-sub">
            Tempos acumulados na sessão — indicadores visuais estimados, não avaliação de alunos.
          </p>
        </>
      )}
      <dl className="answers-list">
        {show(focus, "presence") && (
          <div className="answer-item">
            <dt>Quem esteve presente?</dt>
            <dd>{who}</dd>
          </div>
        )}
        {show(focus, "presence") && (
          <div className="answer-item">
            <dt>Por quanto tempo?</dt>
            <dd>{howLong}</dd>
          </div>
        )}

        {show(focus, "signals") && (
          <div className="answer-item highlight">
            <dt>Sinais visuais observados</dt>
            <dd>
              {renderCatList(observedCats)}
              <p className="muted answers-hint" style={{ marginTop: 12 }}>
                Indicadores derivados
              </p>
              {renderCatList(derivedCats)}
              <p className="muted answers-hint">
                Baixa atenção visual é um indicador temporal (não um detector extra). Episódios
                fundem gaps curtos do mesmo uso contínuo.
              </p>
            </dd>
          </div>
        )}

        {show(focus, "attention") && (
          <div className="answer-item">
            <dt>Atenção durante a observação (perfil)</dt>
            <dd>
              <p className="muted answers-hint">
                Tempo amostrado em cada estado — diferente do evento “Baixa atenção visual”.
              </p>
              <ul className="category-totals compact">
                <li>
                  <strong>Alta</strong>
                  <span>{fmtDur(profile.attention_high_seconds)}</span>
                </li>
                <li>
                  <strong>Moderada</strong>
                  <span>{fmtDur(profile.attention_moderate_seconds)}</span>
                </li>
                <li>
                  <strong>Baixa (estado amostrado)</strong>
                  <span>{fmtDur(profile.attention_low_seconds)}</span>
                </li>
              </ul>
              <p className="muted answers-hint">{attention}</p>
            </dd>
          </div>
        )}

        {show(focus, "expression") && (
          <div className="answer-item">
            <dt>Expressão aparente ao longo da sessão</dt>
            <dd>
              <ul className="category-totals compact">
                <li>
                  <strong>Positiva</strong>
                  <span>{fmtDur(profile.expression_positive_seconds)}</span>
                </li>
                <li>
                  <strong>Neutra</strong>
                  <span>{fmtDur(profile.expression_neutral_seconds)}</span>
                </li>
                <li>
                  <strong>Negativa</strong>
                  <span>{fmtDur(profile.expression_negative_seconds)}</span>
                </li>
                <li className="muted">
                  <strong>Inconclusivo (não entra nos buckets)</strong>
                  <span>{fmtDur(profile.inconclusive_seconds)}</span>
                </li>
              </ul>
              <p className="muted answers-hint">
                {expressionHint}
                {climate && climate !== expressionHint ? ` · Clima da turma: ${climate}` : ""}
              </p>
            </dd>
          </div>
        )}

        {show(focus, "quality") && (
          <div className="answer-item">
            <dt>A câmera conseguiu observar bem?</dt>
            <dd>
              <ul className="category-totals compact">
                <li>
                  <strong>Tempo observável</strong>
                  <span>{fmtDur(profile.observable_seconds)}</span>
                </li>
                <li>
                  <strong>Tempo inconclusivo</strong>
                  <span>{fmtDur(profile.inconclusive_seconds)}</span>
                </li>
              </ul>
              <p className="muted answers-hint">{obsNote}</p>
            </dd>
          </div>
        )}
      </dl>
    </div>
  );
}
