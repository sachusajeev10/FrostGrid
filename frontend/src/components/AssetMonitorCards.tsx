import { BatteryCharging, Flame, Sun } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { BusStepState, FestivalConfig, SelectedEntity, SimulationResult } from '../types/frostgrid';
import { formatKw, formatKwh, formatPct } from '../utils/alerts';

interface AssetMonitorCardsProps {
  config: FestivalConfig;
  simulation: SimulationResult;
  activeStep: BusStepState;
  onSelect: (entity: SelectedEntity) => void;
}

export function AssetMonitorCards({
  config,
  simulation,
  activeStep,
  onSelect,
}: AssetMonitorCardsProps) {
  const chartData = simulation.steps.map((s) => ({
    label: s.hour_label,
    genKw: Number(s.generator_output_kw.toFixed(2)),
    genAvailKw: Number(s.generator_available_kw.toFixed(2)),
    pvUsedKw: Number(s.pv_used_kw.toFixed(2)),
    pvAvailKw: Number(s.pv_available_kw.toFixed(2)),
    socPct: Number((s.battery_soc_end_fraction * 100).toFixed(2)),
    batChargeKw: Number(s.battery_charge_kw.toFixed(2)),
    batDisKw: Number(s.battery_discharge_kw.toFixed(2)),
  }));

  const genUtil =
    activeStep.generator_available_kw > 0
      ? activeStep.generator_output_kw / activeStep.generator_available_kw
      : 0;
  const { kpis } = simulation;

  return (
    <section className="grid gap-4 lg:grid-cols-3">
      {/* Generator Monitoring */}
      <div
        onClick={() => onSelect({ kind: 'ASSET', id: config.generator.asset_id })}
        className="cursor-pointer rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 transition hover:border-amber-400/50"
      >
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Flame className="h-4 w-4 text-amber-400" />
            <h3 className="text-sm font-semibold text-slate-100">Generator Monitoring</h3>
          </div>
          <span
            className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
              activeStep.generator_available_kw <= 0
                ? 'bg-rose-500/20 text-rose-300'
                : activeStep.generator_online
                  ? 'bg-amber-500/20 text-amber-200'
                  : 'bg-slate-700/50 text-slate-300'
            }`}
          >
            {activeStep.generator_available_kw <= 0
              ? 'Outage'
              : activeStep.generator_online
                ? 'Online'
                : 'Standby'}
          </span>
        </div>
        <div className="mb-3 flex items-baseline justify-between text-xs tabular-nums">
          <span className="text-xl font-semibold text-amber-300">
            {formatKw(activeStep.generator_output_kw)}
          </span>
          <span className="text-slate-400">
            Util {formatPct(genUtil)} · 24h {kpis.generator_fuel_total_l.toFixed(0)} L
          </span>
        </div>
        <div className="h-36">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
              <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} interval={15} />
              <YAxis tick={{ fill: '#64748b', fontSize: 10 }} domain={[0, config.generator.rated_power_kw]} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
              />
              <Area type="monotone" dataKey="genKw" name="Output (kW)" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.22} />
              <Line type="stepAfter" dataKey="genAvailKw" name="Available (kW)" stroke="#94a3b8" strokeDasharray="3 3" dot={false} />
              <ReferenceLine x={activeStep.hour_label} stroke="#38bdf8" strokeWidth={1.5} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Solar PV Monitoring */}
      <div
        onClick={() => onSelect({ kind: 'ASSET', id: config.solar_pv.asset_id })}
        className="cursor-pointer rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 transition hover:border-sky-400/50"
      >
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sun className="h-4 w-4 text-sky-400" />
            <h3 className="text-sm font-semibold text-slate-100">Solar PV Generation</h3>
          </div>
          <span className="rounded bg-sky-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-sky-300 tabular-nums">
            {activeStep.effective_irradiance_wm2.toFixed(0)} W/m²
          </span>
        </div>
        <div className="mb-3 flex items-baseline justify-between text-xs tabular-nums">
          <span className="text-xl font-semibold text-sky-300">
            {formatKw(activeStep.pv_used_kw)}
          </span>
          <span className="text-slate-400">
            24h {formatKwh(kpis.pv_used_kwh)} · Curt {kpis.pv_curtailment_kwh.toFixed(1)} kWh
          </span>
        </div>
        <div className="h-36">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
              <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} interval={15} />
              <YAxis tick={{ fill: '#64748b', fontSize: 10 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
              />
              <Area type="monotone" dataKey="pvUsedKw" name="PV Used (kW)" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.25} />
              <Line type="monotone" dataKey="pvAvailKw" name="PV Avail (kW)" stroke="#bae6fd" strokeDasharray="3 3" dot={false} />
              <ReferenceLine x={activeStep.hour_label} stroke="#38bdf8" strokeWidth={1.5} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Battery SOC Monitoring */}
      <div
        onClick={() => onSelect({ kind: 'ASSET', id: config.battery.asset_id })}
        className="cursor-pointer rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 transition hover:border-emerald-400/50"
      >
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BatteryCharging className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-slate-100">Battery SOC</h3>
          </div>
          <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-300 tabular-nums">
            {activeStep.battery_charge_kw > 0.1
              ? `+${activeStep.battery_charge_kw.toFixed(1)} kW`
              : activeStep.battery_discharge_kw > 0.1
                ? `-${activeStep.battery_discharge_kw.toFixed(1)} kW`
                : 'Idle'}
          </span>
        </div>
        <div className="mb-3 flex items-baseline justify-between text-xs tabular-nums">
          <span className="text-xl font-semibold text-emerald-300">
            {formatPct(activeStep.battery_soc_end_fraction)}
          </span>
          <span className="text-slate-400">
            Min {formatPct(kpis.battery_soc_min_reached)} · Loss {kpis.battery_loss_kwh.toFixed(1)} kWh
          </span>
        </div>
        <div className="h-36">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 4, right: 6, left: -24, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
              <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} interval={15} />
              <YAxis tick={{ fill: '#64748b', fontSize: 10 }} domain={[0, 100]} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
              />
              <ReferenceLine
                y={config.battery.soc_min_fraction * 100}
                stroke="#ef4444"
                strokeDasharray="3 3"
              />
              <ReferenceLine
                y={config.battery.soc_max_fraction * 100}
                stroke="#64748b"
                strokeDasharray="3 3"
              />
              <Line type="monotone" dataKey="socPct" name="SOC (%)" stroke="#10b981" strokeWidth={2} dot={false} />
              <ReferenceLine x={activeStep.hour_label} stroke="#38bdf8" strokeWidth={1.5} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </section>
  );
}
