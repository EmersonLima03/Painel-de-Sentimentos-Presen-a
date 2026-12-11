import { Lightbulb } from "lucide-react";
import { fmtDur, fmtPct } from "../../labels";

type Props = {
  presenceSeconds: number | null | undefined;
  observableSeconds: number | null | undefined;
  inconclusiveSeconds: number | null | undefined;
  observablePctAvg: number | null | undefined;
  attentionHigh: number;
  attentionLow: number;
  eyesSeconds: number;
  faceCoveredSeconds: number;
  dominantAttentionLabel: string;
  disclaimer?: string;
};

export function SessionInsightCard({
  presenceSeconds,
  observableSeconds,
  inconclusiveSeconds,
  observablePctAvg,
  attentionHigh,
  attentionLow,
  eyesSeconds,
  faceCoveredSeconds,
  dominantAttentionLabel,
  disclaimer,
}: Props) {
  const bits: string[] = [];
  if (eyesSeconds > 0) bits.push("episódios de olhos fechados ou parcialmente fechados");
  if (faceCoveredSeconds > 0) bits.push("episódios de rosto parcialmente coberto");
  if (attentionLow > 0 && attentionLow >= attentionHigh * 0.15) {
    bits.push("trechos com atenção visual baixa (estado amostrado)");
  }

  const lead =
    dominantAttentionLabel.toLowerCase().includes("alta")
      ? "Atenção visual predominantemente alta"
      : dominantAttentionLabel.toLowerCase().includes("baixa")
        ? "Atenção visual com predominância baixa"
        : dominantAttentionLabel.toLowerCase().includes("moder")
          ? "Atenção visual predominantemente moderada"
          : "Atenção visual ainda sem predominância clara";

  const detail =
    bits.length > 0
      ? `A maior parte do tempo observável está alinhada a esse perfil estimado. Foram identificados alguns ${bits.join(" e ")}.`
      : "A maior parte da sessão apresentou esse perfil estimado de atenção visual, sem outros sinais comportamentais acumulados.";

  return (
    <div className="insight-stack">
      <article className="rpt-card">
        <header className="rpt-card-head">
          <h3>Resumo da sessão</h3>
        </header>
        <dl className="summary-kv">
          <div>
            <dt>Tempo de presença</dt>
            <dd>{fmtDur(presenceSeconds)}</dd>
          </div>
          <div>
            <dt>Tempo observável</dt>
            <dd>{fmtDur(observableSeconds)}</dd>
          </div>
          <div>
            <dt>Tempo inconclusivo</dt>
            <dd>{fmtDur(inconclusiveSeconds)}</dd>
          </div>
          <div>
            <dt>Observabilidade média</dt>
            <dd>{observablePctAvg != null ? fmtPct(observablePctAvg) : "—"}</dd>
          </div>
        </dl>
      </article>

      <aside className="insight-callout" role="note">
        <div className="insight-callout-title">
          <Lightbulb size={18} strokeWidth={1.75} aria-hidden />
          <strong>{lead}</strong>
        </div>
        <p>{detail}</p>
        <p className="insight-disclaimer">
          {disclaimer ||
            "Indicadores estimados a partir de sinais visuais. Não constituem diagnóstico, avaliação psicológica ou comprovação de aprendizagem."}
        </p>
      </aside>
    </div>
  );
}
