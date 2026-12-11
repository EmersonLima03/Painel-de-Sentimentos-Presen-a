import { fmtDur } from "../../labels";

export type DistRow = {
  id: string;
  label: string;
  seconds: number;
  color: string;
};

type Props = {
  title: string;
  subtitle?: string;
  rows: DistRow[];
};

export function DistributionBars({ title, subtitle, rows }: Props) {
  const total = rows.reduce((acc, r) => acc + Math.max(0, r.seconds || 0), 0);
  const max = Math.max(...rows.map((r) => r.seconds || 0), 1);

  return (
    <article className="rpt-card dist-card">
      <header className="rpt-card-head">
        <h3>{title}</h3>
        {subtitle ? <p className="muted">{subtitle}</p> : null}
      </header>
      <div className="dist-stack" aria-hidden>
        {rows.map((r) => {
          const pct = total > 0 ? Math.round((r.seconds / total) * 100) : 0;
          return (
            <div key={r.id} className="dist-stack-seg" style={{ flex: Math.max(r.seconds, 0.001), background: r.color }} title={`${r.label}: ${pct}%`} />
          );
        })}
      </div>
      <ul className="dist-rows">
        {rows.map((r) => {
          const pct = total > 0 ? Math.round((r.seconds / total) * 100) : 0;
          const width = Math.max(2, Math.round((r.seconds / max) * 100));
          return (
            <li key={r.id}>
              <span className="dist-dot" style={{ background: r.color }} aria-hidden />
              <span className="dist-label">{r.label}</span>
              <div className="dist-bar-track" aria-hidden>
                <div className="dist-bar-fill" style={{ width: `${width}%`, background: r.color }} />
              </div>
              <span className="dist-dur">{fmtDur(r.seconds)}</span>
              <span className="dist-pct">{pct}%</span>
            </li>
          );
        })}
      </ul>
    </article>
  );
}
