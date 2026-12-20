import {
  AlertTriangle,
  Award,
  Download,
  Printer,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ResiliencePassport } from '../types/frostgrid';
import { formatKwh, formatPct } from '../utils/alerts';

interface ResiliencePassportViewProps {
  passport: ResiliencePassport | null;
  loading: boolean;
  onGenerate: () => void;
}

export function ResiliencePassportView({
  passport,
  loading,
  onGenerate,
}: ResiliencePassportViewProps) {
  const handleExportJson = () => {
    if (!passport) return;
    const blob = new Blob([JSON.stringify(passport, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${passport.passport_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  if (!passport) {
    return (
      <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-10 text-center">
        <Award className="mx-auto h-10 w-10 text-sky-400" />
        <h2 className="mt-3 text-lg font-semibold text-slate-50">
          Energy Resilience Passport
        </h2>
        <p className="mx-auto mt-2 max-w-xl text-sm text-slate-400">
          Run the transparent 8-dimension stress assessment across all orthogonal crisis scenarios
          to generate a formula-backed report comparing the Baseline and Resilience-Upgraded
          configurations.
        </p>
        <button
          type="button"
          disabled={loading}
          onClick={onGenerate}
          className="mt-5 inline-flex items-center gap-2 rounded-lg bg-sky-500 px-5 py-2.5 text-xs font-semibold text-frost-950 transition hover:bg-sky-400 disabled:opacity-50"
        >
          <ShieldCheck className="h-4 w-4" />
          {loading ? 'Evaluating All Scenarios...' : 'Generate Energy Resilience Passport'}
        </button>
      </div>
    );
  }

  const { baseline, improved } = passport;

  const radarData = baseline.dimensions.map((bDim, idx) => {
    const iDim = improved.dimensions[idx];
    return {
      dimension: bDim.name.replace(' Performance', '').replace(' Capability', ''),
      Baseline: Number(bDim.score.toFixed(1)),
      Improved: Number(iDim.score.toFixed(1)),
    };
  });

  const barData = baseline.dimensions.map((bDim, idx) => {
    const iDim = improved.dimensions[idx];
    return {
      name: bDim.name.split(' ')[0],
      fullName: bDim.name,
      Baseline: Number(bDim.score.toFixed(1)),
      Improved: Number(iDim.score.toFixed(1)),
    };
  });

  return (
    <div className="space-y-4">
      {/* Unmistakable prototype certification notice */}
      <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-950/30 px-4 py-3 text-xs text-amber-100">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <div>
          <strong className="uppercase tracking-wider text-amber-300">Notice:</strong>{' '}
          {passport.certification_notice}
        </div>
      </div>

      {/* Passport Header Card */}
      <section className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-sky-300">{passport.passport_id}</span>
              <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                Baseline Isolated: {passport.baseline_config_isolated ? 'VERIFIED' : 'FAIL'}
              </span>
              <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
                SIMULATED_RESULT · SYNTHETIC
              </span>
            </div>
            <h2 className="mt-1.5 text-xl font-semibold text-slate-50">
              Energy Resilience Passport — {passport.festival_name}
            </h2>
            <p className="mt-1 max-w-3xl text-sm text-slate-300">{passport.executive_summary}</p>
            <p className="mt-2 text-xs text-slate-400">{passport.methodology_summary}</p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2 print:hidden">
            <button
              type="button"
              onClick={handleExportJson}
              className="inline-flex items-center gap-1.5 rounded-lg border border-frost-600 bg-frost-850 px-3 py-2 text-xs font-medium text-slate-200 hover:border-sky-400 hover:text-sky-200"
            >
              <Download className="h-3.5 w-3.5" /> Export JSON
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-frost-600 bg-frost-850 px-3 py-2 text-xs font-medium text-slate-200 hover:border-sky-400 hover:text-sky-200"
            >
              <Printer className="h-3.5 w-3.5" /> Print Report
            </button>
          </div>
        </div>

        {/* Hero Baseline vs Improved Comparison */}
        <div className="mt-5 grid gap-3 md:grid-cols-3">
          <ScoreHero
            label="Baseline Configuration"
            score={baseline.overall_score}
            grade={baseline.grade}
            meta={`${baseline.generator_rated_kw} kW gen · ${baseline.battery_capacity_kwh} kWh BESS (${formatPct(baseline.battery_init_soc_fraction)} SOC)`}
            tone="baseline"
          />
          <ScoreHero
            label="Improved Configuration"
            score={improved.overall_score}
            grade={improved.grade}
            meta={`${improved.generator_rated_kw} kW gen · ${improved.battery_capacity_kwh} kWh BESS (${formatPct(improved.battery_init_soc_fraction)} SOC)`}
            tone="improved"
          />
          <div className="flex flex-col justify-between rounded-xl border border-frost-700 bg-frost-950/70 p-4 tabular-nums">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Net Resilience Gain</span>
              <TrendingUp className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-3xl font-bold text-emerald-300">
              {passport.score_delta >= 0 ? '+' : ''}
              {passport.score_delta.toFixed(1)} pts
            </div>
            <div className="mt-2 space-y-1 text-[11px] text-slate-300">
              <div>
                Compound unserved (RB): {formatKwh(baseline.compound_unserved_rb_kwh)} →{' '}
                <strong className="text-emerald-300">{formatKwh(improved.compound_unserved_rb_kwh)}</strong>
              </div>
              <div>
                Critical autonomy: {baseline.battery_autonomy_hours.toFixed(2)} h →{' '}
                <strong className="text-emerald-300">{improved.battery_autonomy_hours.toFixed(2)} h</strong>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Visual Comparison: Radar + Bar Charts */}
      <section className="grid gap-4 xl:grid-cols-2">
        <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-100">
            8-Dimension Resilience Profile (Radar)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke="#1d3258" />
                <PolarAngleAxis dataKey="dimension" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 9 }} />
                <Radar name="Baseline" dataKey="Baseline" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.22} />
                <Radar name="Improved" dataKey="Improved" stroke="#10b981" fill="#10b981" fillOpacity={0.25} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-100">
            Dimension Score Comparison (0–100)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
                <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} />
                <Tooltip
                  labelFormatter={(_, payload) => payload?.[0]?.payload?.fullName ?? ''}
                  contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Baseline" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Improved" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Transparent Methodology Table */}
      <section className="overflow-x-auto rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
        <h3 className="mb-1 text-sm font-semibold text-slate-100">
          Transparent Scoring Methodology (Weights Sum = 100%, Non-Double-Counted)
        </h3>
        <p className="mb-3 text-xs text-slate-400">
          Every dimension lists its exact formula, simulation source, baseline/improved score, and known modelling limitation.
        </p>
        <table className="w-full min-w-[920px] text-left text-xs tabular-nums">
          <thead className="border-b border-frost-800 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-2 pr-3">Dimension</th>
              <th className="py-2 pr-2 text-right">Weight</th>
              <th className="py-2 pr-2 text-right">Baseline</th>
              <th className="py-2 pr-2 text-right">Improved</th>
              <th className="py-2 pr-3 text-right">Delta</th>
              <th className="py-2 pr-3">Formula &amp; Source Scenario</th>
              <th className="py-2">Known Limitation</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-frost-800/70">
            {baseline.dimensions.map((bDim, idx) => {
              const iDim = improved.dimensions[idx];
              const delta = passport.dimension_deltas[bDim.dimension_id] ?? 0;
              return (
                <tr key={bDim.dimension_id} className="align-top hover:bg-frost-850/50">
                  <td className="py-2.5 pr-3 font-medium text-slate-100">
                    {bDim.name}
                    <div className="text-[10px] font-normal text-slate-400">{bDim.inputs_summary}</div>
                  </td>
                  <td className="py-2.5 pr-2 text-right text-slate-300">
                    {(bDim.weight * 100).toFixed(0)}%
                  </td>
                  <td className={`py-2.5 pr-2 text-right font-semibold ${scoreColor(bDim.score)}`}>
                    {bDim.score.toFixed(1)}
                  </td>
                  <td className={`py-2.5 pr-2 text-right font-semibold ${scoreColor(iDim.score)}`}>
                    {iDim.score.toFixed(1)}
                  </td>
                  <td className={`py-2.5 pr-3 text-right font-semibold ${delta > 0 ? 'text-emerald-300' : 'text-slate-400'}`}>
                    {delta >= 0 ? '+' : ''}
                    {delta.toFixed(1)}
                  </td>
                  <td className="py-2.5 pr-3 text-[11px] text-slate-300">
                    <div className="font-mono text-sky-200">{bDim.formula}</div>
                    <div className="mt-0.5 text-slate-400">Source: {bDim.source_scenarios}</div>
                  </td>
                  <td className="py-2.5 text-[11px] text-slate-400">{bDim.limitation}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      {/* Upgrade Spec Changes + Actionable Recommendations */}
      <section className="grid gap-4 xl:grid-cols-12">
        <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">
            Proposed Resilience Upgrade Changes
          </h3>
          <div className="space-y-2.5 text-xs">
            {passport.upgrade_changes.map((chg) => (
              <div key={chg.parameter} className="rounded-lg border border-frost-800 bg-frost-950/70 p-3">
                <div className="font-semibold text-slate-100">{chg.parameter}</div>
                <div className="mt-1 font-mono text-[11px] text-slate-300 tabular-nums">
                  {chg.baseline_value} → <span className="text-emerald-300">{chg.improved_value}</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">{chg.engineering_rationale}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-7">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">
            Actionable Recommendations (Baseline Weaknesses)
          </h3>
          <div className="space-y-2.5 text-xs">
            {baseline.recommendations.map((rec) => {
              const badge =
                rec.priority === 'HIGH'
                  ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                  : rec.priority === 'MEDIUM'
                    ? 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                    : 'border-sky-500/40 bg-sky-500/15 text-sky-200';
              return (
                <div key={rec.dimension_id} className="rounded-lg border border-frost-800 bg-frost-950/70 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase ${badge}`}>
                        {rec.priority}
                      </span>
                      <span className="font-semibold text-slate-100">{rec.dimension_name}</span>
                    </div>
                    <span className="font-mono text-[11px] text-slate-400 tabular-nums">
                      Score: {rec.current_score.toFixed(1)}/100
                    </span>
                  </div>
                  <p className="mt-1.5 flex items-start gap-1.5 text-slate-200">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                    <span>{rec.recommendation}</span>
                  </p>
                  <p className="mt-1 text-[11px] text-emerald-300/90">
                    Expected impact: {rec.expected_impact}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </div>
  );
}

function ScoreHero({
  label,
  score,
  grade,
  meta,
  tone,
}: {
  label: string;
  score: number;
  grade: string;
  meta: string;
  tone: 'baseline' | 'improved';
}) {
  return (
    <div
      className={`rounded-xl border p-4 tabular-nums ${
        tone === 'improved'
          ? 'border-emerald-500/40 bg-emerald-950/20'
          : 'border-sky-500/35 bg-sky-950/20'
      }`}
    >
      <div className="flex items-center justify-between text-xs text-slate-300">
        <span>{label}</span>
        <span
          className={`rounded-md px-2 py-0.5 text-xs font-bold ${
            tone === 'improved'
              ? 'bg-emerald-500/20 text-emerald-200'
              : 'bg-sky-500/20 text-sky-200'
          }`}
        >
          Grade {grade}
        </span>
      </div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span className="text-3xl font-bold text-slate-50">{score.toFixed(1)}</span>
        <span className="text-sm text-slate-400">/ 100</span>
      </div>
      <div className="mt-2 text-[11px] text-slate-400">{meta}</div>
    </div>
  );
}

function scoreColor(score: number): string {
  if (score >= 85) return 'text-emerald-300';
  if (score >= 70) return 'text-sky-300';
  if (score >= 55) return 'text-amber-300';
  return 'text-rose-400';
}
