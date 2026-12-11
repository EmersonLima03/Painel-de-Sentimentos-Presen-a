import { Smartphone, EyeOff, UserRound, ShieldOff, Activity } from "lucide-react";
import { fmtDur } from "../../labels";
import type { LucideIcon } from "lucide-react";
import {
  DERIVED_CATEGORY_ORDER,
  OBSERVED_CATEGORY_ORDER,
  pedagogicalCategoryLabel,
  pedagogicalCategorySubtitle,
  type CategoryId,
} from "../../pedagogicalSignals";

type Category = {
  category_id: string;
  label_pt: string;
  total_seconds: number;
  occurrence_count?: number;
};

const ICONS: Record<string, LucideIcon> = {
  phone: Smartphone,
  eyes: EyeOff,
  head_down: UserRound,
  face_covered: ShieldOff,
  low_attention: Activity,
};

type Props = {
  categories: Category[];
};

function rowsFor(order: CategoryId[], categories: Category[]) {
  const map = new Map(categories.map((c) => [c.category_id, c]));
  return order.map((id) => {
    const c = map.get(id);
    return {
      id,
      label: pedagogicalCategoryLabel(id, c?.label_pt),
      subtitle: pedagogicalCategorySubtitle(id),
      seconds: Number(c?.total_seconds) || 0,
      count: c?.occurrence_count,
    };
  });
}

function SignalGroup({
  title,
  subtitle,
  rows,
  derived,
}: {
  title: string;
  subtitle: string;
  rows: ReturnType<typeof rowsFor>;
  derived?: boolean;
}) {
  return (
    <div className={`signal-group ${derived ? "derived" : "observed"}`}>
      <header className="signal-group-head">
        <h4>{title}</h4>
        <p className="muted">{subtitle}</p>
      </header>
      <ul className="signal-rows">
        {rows.map((r) => {
          const Icon = ICONS[r.id] || Activity;
          const observed = r.seconds > 0;
          return (
            <li key={r.id} className={observed ? "observed" : "idle"}>
              <span className="signal-ico" aria-hidden>
                <Icon size={18} strokeWidth={1.75} />
              </span>
              <div className="signal-main">
                <strong>{r.label}</strong>
                {r.subtitle ? <span className="signal-sub muted">{r.subtitle}</span> : null}
                <span className="signal-meta">
                  {observed ? fmtDur(r.seconds) : "0s"}
                  {r.count && r.count > 1 ? ` · ${r.count} episódios` : ""}
                </span>
              </div>
              <span className={`signal-badge ${observed ? (derived ? "info" : "warn") : "muted"}`}>
                {observed ? "Observado" : "Não observado"}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function BehavioralSignalsCard({ categories }: Props) {
  const observed = rowsFor(OBSERVED_CATEGORY_ORDER, categories);
  const derived = rowsFor(DERIVED_CATEGORY_ORDER, categories);
  const anyObserved = observed.some((r) => r.seconds > 0);
  const anyDerived = derived.some((r) => r.seconds > 0);

  return (
    <article className="rpt-card signals-card signals-card--taxonomy">
      <header className="rpt-card-head">
        <h3>Sinais e indicadores da sessão</h3>
        <p className="muted">Organizados por camada — sem duplicar o mesmo evento com nomes diferentes.</p>
      </header>

      {!anyObserved && !anyDerived ? (
        <p className="rpt-empty muted">Nenhum sinal visual identificado nesta sessão.</p>
      ) : (
        <>
          <SignalGroup
            title="Sinais visuais observados"
            subtitle="O que a câmera registrou como episódio visual na sessão."
            rows={observed}
          />
          <SignalGroup
            title="Indicadores derivados"
            subtitle="Indicadores calculados a partir dos sinais e do estado de atenção — não são detectores extras."
            rows={derived}
            derived
          />
          {anyDerived ? (
            <p className="signal-derived-note muted">
              <strong>Baixa atenção visual</strong> — indicador baseado nos sinais visuais observados
              durante a aula. Pode estar associado a diferentes sinais e não representa, por si só,
              diagnóstico ou aprendizagem.
            </p>
          ) : null}
        </>
      )}
    </article>
  );
}
