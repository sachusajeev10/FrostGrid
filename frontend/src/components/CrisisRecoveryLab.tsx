import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  PlayCircle,
  ShieldCheck,
  SlidersHorizontal,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ScenarioRunResult, ScenarioSpec } from '../types/frostgrid';
import { ZONE_SHORT_NAMES, formatKw, formatKwh, formatPct } from '../utils/alerts';

interface CrisisRecoveryLabProps {
  presets: ScenarioSpec[];
  selectedPresetId: string;
  scenarioResult: ScenarioRunResult | null;
  running: boolean;
  onSelectPreset: (spec: ScenarioSpec) => void;
  onRunScenario: (spec: ScenarioSpec) => void;
  onInspectStateOnTwin: (state: 'BASELINE' | 'DISRUPTED' | 'RECOVERED') => void;
}

export function CrisisRecoveryLab({
  presets,
  selectedPresetId,
  scenarioResult,
  running,
  onSelectPreset,
  onRunScenario,
  onInspectStateOnTwin,
}: CrisisRecoveryLabProps) {
  const activePreset = presets.find((p) => p.scenario_id === selectedPresetId) ?? presets[0];

  const barData = scenarioResult
    ? scenarioResult.state_comparison.map((row) => ({
        state: row.state_label,
        criticalUnserved: Number(row.critical_unserved_kwh.toFixed(1)),
        essentialUnserved: Number(row.essential_unserved_kwh.toFixed(1)),
        flexCurtailment: Number(row.flexible_curtailment_kwh.toFixed(1)),
      }))
    : [];

  return (
    <div className="space-y-4">
      {/* Preset selector strip */}
      <section className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-sky-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Crisis Scenario Stress Tests (6 Isolated Presets)
              </h2>
              <p className="text-xs text-slate-400">
                Each scenario clones the immutable baseline config, executes Disrupted (rule-based) and Recovered (SciPy LP) runs, and verifies zero baseline mutation.
              </p>
            </div>
          </div>
          {activePreset && (
            <button
              type="button"
              disabled={running}
              onClick={() => onRunScenario(activePreset)}
              className="flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-frost-950 transition hover:bg-sky-400 disabled:opacity-50"
            >
              <PlayCircle className="h-4 w-4" />
              {running ? 'Running Stress Test...' : 'Run Stress Test & Recovery'}
            </button>
          )}
        </div>

        <div className="grid gap-2.5 md:grid-cols-2 xl:grid-cols-3">
          {presets.map((preset) => {
            const selected = preset.scenario_id === selectedPresetId;
            return (
              <button
                key={preset.scenario_id}
                type="button"
                onClick={() => onSelectPreset(preset)}
                className={`rounded-lg border p-3 text-left transition ${
                  selected
                    ? 'border-sky-400/70 bg-frost-800/90 ring-1 ring-sky-400/30'
                    : 'border-frost-800 bg-frost-950/70 hover:border-frost-600'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-100">{preset.name}</span>
                  <span className="font-mono text-[10px] text-sky-300">{preset.scenario_id}</span>
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{preset.description}</p>
              </button>
            );
          })}
        </div>
      </section>

      {!scenarioResult ? (
        <div className="rounded-xl border border-frost-800 bg-frost-900/60 p-8 text-center text-sm text-slate-400">
          Select a crisis preset above and click <strong className="text-slate-200">Run Stress Test &amp; Recovery</strong> to generate isolated Baseline vs Disrupted vs Recovered analytics.
        </div>
      ) : (
        <>
          {/* Immutability & Twin Jump Bar */}
          <div className="flex flex-col gap-3 rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2 text-xs text-emerald-200">
              <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>
                <strong>Baseline Isolation Verified:</strong>{' '}
                {scenarioResult.baseline_isolated ? 'Unchanged' : 'FAILED'} · hash{' '}
                <span className="font-mono">{scenarioResult.baseline_config_hash_before.slice(0, 10)}</span>{' '}
                ==={' '}
                <span className="font-mono">{scenarioResult.baseline_config_hash_after.slice(0, 10)}</span>{' '}
                · LP Recovery:{' '}
                <span className="font-semibold">{scenarioResult.recovered_status}</span>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] text-slate-400">Inspect on Twin:</span>
              {(['BASELINE', 'DISRUPTED', 'RECOVERED'] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => onInspectStateOnTwin(st)}
                  className="inline-flex items-center gap-1 rounded-md border border-frost-600 bg-frost-900 px-2.5 py-1 text-[11px] font-medium text-slate-200 transition hover:border-sky-400 hover:text-sky-200"
                >
                  {st} <ArrowRight className="h-3 w-3" />
                </button>
              ))}
            </div>
          </div>

          {/* 3-State Comparison Table + Bar Chart */}
          <section className="grid gap-4 xl:grid-cols-12">
            <div className="overflow-x-auto rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-8">
              <h3 className="mb-3 text-sm font-semibold text-slate-100">
                Baseline vs Disrupted vs Recovered Comparison — {scenarioResult.scenario.name}
              </h3>
              <table className="w-full min-w-[600px] text-left text-xs tabular-nums">
                <thead className="border-b border-frost-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2">State</th>
                    <th className="py-2">Mode</th>
                    <th className="py-2 text-right">Demand</th>
                    <th className="py-2 text-right">Flex Curt.</th>
                    <th className="py-2 text-right">Ess. Unsv.</th>
                    <th className="py-2 text-right">Crit. Unsv.</th>
                    <th className="py-2 text-right">Crit. Cov.</th>
                    <th className="py-2 text-right">Min SOC</th>
                    <th className="py-2 text-right">Fuel (L)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-frost-800/70">
                  {scenarioResult.state_comparison.map((row) => {
                    const badgeCls =
                      row.state_label === 'BASELINE'
                        ? 'text-sky-300'
                        : row.state_label === 'DISRUPTED'
                          ? 'text-rose-300'
                          : 'text-emerald-300';
                    return (
                      <tr key={row.state_label} className="hover:bg-frost-850/60">
                        <td className={`py-2.5 font-semibold ${badgeCls}`}>{row.state_label}</td>
                        <td className="py-2.5 text-slate-400">{row.dispatch_mode}</td>
                        <td className="py-2.5 text-right text-slate-200">{formatKwh(row.total_demand_kwh)}</td>
                        <td className="py-2.5 text-right text-amber-300">{formatKwh(row.flexible_curtailment_kwh)}</td>
                        <td className="py-2.5 text-right text-orange-300">{formatKwh(row.essential_unserved_kwh)}</td>
                        <td className={`py-2.5 text-right font-semibold ${row.critical_unserved_kwh > 0.01 ? 'text-rose-400' : 'text-emerald-300'}`}>
                          {formatKwh(row.critical_unserved_kwh)}
                        </td>
                        <td className="py-2.5 text-right text-slate-100">{formatPct(row.critical_coverage_fraction)}</td>
                        <td className="py-2.5 text-right text-slate-300">{formatPct(row.battery_soc_min_fraction)}</td>
                        <td className="py-2.5 text-right text-slate-300">{row.generator_fuel_l.toFixed(0)} L</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-4">
              <h3 className="mb-2 text-sm font-semibold text-slate-100">Shortfall Impact (kWh)</h3>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={barData} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
                    <XAxis dataKey="state" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 10 }} />
                    <Bar dataKey="flexCurtailment" name="Flex Curt" fill="#fbbf24" />
                    <Bar dataKey="essentialUnserved" name="Ess Unsv" fill="#fb923c" />
                    <Bar dataKey="criticalUnserved" name="Crit Unsv" fill="#ef4444" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Vulnerable Zones + Recovery Requirements */}
          <section className="grid gap-4 xl:grid-cols-12">
            <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-7">
              <h3 className="mb-3 text-sm font-semibold text-slate-100">Vulnerable Zones (Ranked)</h3>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {scenarioResult.vulnerable_zones.map((vz) => {
                  const tone =
                    vz.severity === 'CRITICAL'
                      ? 'border-rose-500/50 bg-rose-950/30'
                      : vz.severity === 'HIGH'
                        ? 'border-orange-500/40 bg-orange-950/25'
                        : vz.severity === 'MODERATE'
                          ? 'border-amber-500/40 bg-amber-950/20'
                          : 'border-frost-800 bg-frost-950/60';
                  const textTone =
                    vz.severity === 'CRITICAL'
                      ? 'text-rose-300'
                      : vz.severity === 'HIGH'
                        ? 'text-orange-300'
                        : vz.severity === 'MODERATE'
                          ? 'text-amber-300'
                          : 'text-emerald-300';
                  return (
                    <div key={vz.zone_id} className={`rounded-lg border p-3 text-xs ${tone}`}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-100">
                          Zone {vz.zone_code} · {ZONE_SHORT_NAMES[vz.zone_id]}
                        </span>
                        <span className={`text-[10px] font-bold uppercase ${textTone}`}>{vz.severity}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-300">{vz.vulnerability_reason}</p>
                      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-slate-400 tabular-nums">
                        <span>Unsv: {formatKwh(vz.unserved_kwh)}</span>
                        <span>Curt: {formatKwh(vz.flexible_curtailed_kwh)}</span>
                        <span>Peak gap: {formatKw(vz.peak_shortfall_kw)}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-5">
              <div className="mb-3 flex items-center gap-2">
                <Zap className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-slate-100">Recovery Requirements</h3>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs tabular-nums">
                <div className="rounded-lg border border-frost-800 bg-frost-950/70 p-2.5">
                  <div className="text-[10px] text-slate-400">Extra Backup Power</div>
                  <div className="mt-0.5 text-base font-semibold text-amber-300">
                    {formatKw(scenarioResult.recovery_requirements.additional_backup_power_kw)}
                  </div>
                </div>
                <div className="rounded-lg border border-frost-800 bg-frost-950/70 p-2.5">
                  <div className="text-[10px] text-slate-400">Extra Storage (η-adj.)</div>
                  <div className="mt-0.5 text-base font-semibold text-emerald-300">
                    {formatKwh(scenarioResult.recovery_requirements.additional_storage_energy_kwh)}
                  </div>
                </div>
              </div>
              <ul className="mt-3 space-y-1.5 text-xs text-slate-300">
                {scenarioResult.recovery_requirements.recommended_actions.map((action, idx) => (
                  <li key={idx} className="flex items-start gap-2 rounded-lg border border-frost-800 bg-frost-950/50 px-2.5 py-2">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                    <span>{action}</span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          {/* Priority-Based Load Restoration Timeline */}
          <section className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-100">
                  Priority-Based Load Restoration Timeline
                </h3>
                <p className="text-xs text-slate-400">{scenarioResult.recovery_timeline.summary_note}</p>
              </div>
              <span className="rounded border border-frost-700 bg-frost-950 px-2.5 py-1 text-[11px] text-slate-300 tabular-nums">
                Reserve Buffer: {formatKw(scenarioResult.recovery_timeline.reserve_buffer_kw)}
              </span>
            </div>

            {scenarioResult.recovery_timeline.events.length === 0 ? (
              <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-950/20 px-3 py-2.5 text-xs text-emerald-200">
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                Zero loads required shedding or restoration in this scenario.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-xs tabular-nums">
                  <thead className="border-b border-frost-800 text-[11px] uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="py-2">Time</th>
                      <th className="py-2">Rank</th>
                      <th className="py-2">Criticality</th>
                      <th className="py-2">Load</th>
                      <th className="py-2">Zone</th>
                      <th className="py-2 text-right">Restored</th>
                      <th className="py-2 text-right">Margin Left</th>
                      <th className="py-2 pl-4">Rationale</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-frost-800/70">
                    {scenarioResult.recovery_timeline.events.map((ev, idx) => (
                      <tr key={`${ev.step}-${ev.load_id}-${idx}`} className="hover:bg-frost-850/60">
                        <td className="py-2 font-mono font-semibold text-sky-300">{ev.hour_label}</td>
                        <td className="py-2 text-slate-300">P{ev.priority_rank}</td>
                        <td className="py-2">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                              ev.criticality === 'CRITICAL'
                                ? 'bg-rose-500/20 text-rose-200'
                                : ev.criticality === 'ESSENTIAL'
                                  ? 'bg-amber-500/20 text-amber-200'
                                  : ev.criticality === 'FLEXIBLE'
                                    ? 'bg-sky-500/20 text-sky-200'
                                    : 'bg-purple-500/20 text-purple-200'
                            }`}
                          >
                            {ev.criticality}
                          </span>
                        </td>
                        <td className="py-2 text-slate-100">{ev.load_name}</td>
                        <td className="py-2 text-slate-400">{ZONE_SHORT_NAMES[ev.zone_id]}</td>
                        <td className="py-2 text-right text-emerald-300">{formatKw(ev.restored_kw)}</td>
                        <td className="py-2 text-right text-slate-300">{formatKw(ev.remaining_headroom_kw)}</td>
                        <td className="py-2 pl-4 text-[11px] text-slate-400">{ev.rationale}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
