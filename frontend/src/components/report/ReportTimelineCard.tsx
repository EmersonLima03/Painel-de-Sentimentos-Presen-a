import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtPct } from "../../labels";

type Sample = {
  t?: number;
  t_minutes?: number;
  observable_pct?: number | null;
  apparent_climate?: string;
};

type Props = {
  climateTimeline?: Sample[];
};

function climateToScore(c: string | undefined): number | null {
  if (!c) return null;
  const s = c.toLowerCase();
  if (s.includes("positive")) return 85;
  if (s.includes("neutral")) return 55;
  if (s.includes("negative")) return 25;
  if (s.includes("inconclusive") || s.includes("mixed") || s.includes("surprise")) return 40;
  return null;
}

export function ReportTimelineCard({ climateTimeline = [] }: Props) {
  const data = climateTimeline
    .filter((s) => s.observable_pct != null || s.apparent_climate)
    .map((s) => ({
      min: Number(((s.t ?? 0) / 60).toFixed(1)),
      observavel: s.observable_pct != null ? Math.round(Number(s.observable_pct)) : null,
      climaScore: climateToScore(s.apparent_climate),
      clima: s.apparent_climate || "",
    }));

  return (
    <article className="rpt-card timeline-card">
      <header className="rpt-card-head">
        <h3>Linha do tempo da aula</h3>
        <p className="muted">Evolução da observabilidade e do clima aparente ao longo da sessão.</p>
      </header>
      {data.length === 0 ? (
        <p className="rpt-empty muted">Ainda coletando amostras da sessão…</p>
      ) : (
        <div className="rpt-chart-wrap">
          <ResponsiveContainer width="100%" height={240}>
            <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="obsFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#2EA8FF" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#2EA8FF" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#1B3A50" strokeDasharray="3 6" vertical={false} />
              <XAxis
                dataKey="min"
                tickFormatter={(v) => `${v}m`}
                stroke="#8FAEC2"
                tick={{ fill: "#8FAEC2", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                domain={[0, 100]}
                tickFormatter={(v) => `${v}%`}
                stroke="#8FAEC2"
                tick={{ fill: "#8FAEC2", fontSize: 11 }}
                width={40}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  background: "#0D1D2A",
                  border: "1px solid #1B3A50",
                  borderRadius: 10,
                  color: "#F3F7FA",
                }}
                formatter={(value: any, name: string) => {
                  if (name === "observavel") return [fmtPct(Number(value)), "Observável"];
                  if (name === "climaScore") return [fmtPct(Number(value)), "Clima (proxy)"];
                  return [value, name];
                }}
                labelFormatter={(label) => `${label} min`}
              />
              <Area
                type="monotone"
                dataKey="observavel"
                stroke="#2EA8FF"
                fill="url(#obsFill)"
                strokeWidth={2}
                connectNulls
                name="observavel"
              />
              <Area
                type="monotone"
                dataKey="climaScore"
                stroke="#8B7CFF"
                fill="transparent"
                strokeWidth={1.5}
                strokeDasharray="4 4"
                connectNulls
                name="climaScore"
              />
            </AreaChart>
          </ResponsiveContainer>
          <div className="rpt-chart-legend">
            <span>
              <i style={{ background: "#2EA8FF" }} /> Observabilidade
            </span>
            <span>
              <i style={{ background: "#8B7CFF" }} /> Clima aparente (proxy visual)
            </span>
          </div>
        </div>
      )}
    </article>
  );
}
