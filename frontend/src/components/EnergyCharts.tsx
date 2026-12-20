import { AlertTriangle, CheckCircle2, Info } from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {
  BindingConstraintNote,
  BusStepState,
  FestivalConfig,
  SimulationResult,
} from '../types/frostgrid';
import { ZONE_COLORS, ZONE_SHORT_NAMES, deriveStepAlerts } from '../utils/alerts';

interface EnergyChartsProps {
  config: FestivalConfig;
  simulation: SimulationResult;
  activeStep: BusStepState;
  lpNotes: BindingConstraintNote[];
}

export function EnergyCharts({ config, simulation, activeStep, lpNotes }: EnergyChartsProps) {
  const balanceData = simulation.steps.map((s) => ({
    label: s.hour_label,
    generator: Number(s.generator_output_kw.toFixed(2)),
    solar: Number(s.pv_used_kw.toFixed(2)),
    batDischarge: Number(s.battery_discharge_kw.toFixed(2)),
    curtailed: Number(s.flexible_curtailment_kw.toFixed(2)),
    unserved: Number(s.total_unserved_kw.toFixed(2)),
    demandPlusCharge: Number((s.total_demand_kw + s.battery_charge_kw).toFixed(2)),
  }));

  const zoneData = simulation.steps.map((s) => ({
    label: s.hour_label,
    A: Number((s.zone_demand_kw.A_HEATED_TENTS ?? 0).toFixed(2)),
    B: Number((s.zone_demand_kw.B_FOOD_BEVERAGE ?? 0).toFixed(2)),
    C: Number((s.zone_demand_kw.C_DECORATIVE_LIGHTING ?? 0).toFixed(2)),
    D: Number((s.zone_demand_kw.D_ENTERTAINMENT_STAGE ?? 0).toFixed(2)),
    E: Number((s.zone_demand_kw.E_ADMIN_SAFETY ?? 0).toFixed(2)),
  }));

  const alerts = deriveStepAlerts(config, activeStep, lpNotes);

  return (
    <section className="grid gap-4 xl:grid-cols-12">
      {/* Energy Balance Chart */}
      <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">24-Hour Energy Balance</h2>
            <p className="text-xs text-slate-400">
              Stacked supply + sheds (kW) vs total demand + battery charging.
            </p>
          </div>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={balanceData} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
              <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} interval={11} />
              <YAxis tick={{ fill: '#64748b', fontSize: 10 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
              />
              <Legend wrapperStyle={{ fontSize: 10 }} />
              <Area type="monotone" dataKey="generator" stackId="1" name="Generator" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.55} />
              <Area type="monotone" dataKey="solar" stackId="1" name="Solar PV" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.65} />
              <Area type="monotone" dataKey="batDischarge" stackId="1" name="BESS Disch" stroke="#818cf8" fill="#818cf8" fillOpacity={0.6} />
              <Area type="monotone" dataKey="curtailed" stackId="1" name="Flex Curt" stroke="#fb923c" fill="#fb923c" fillOpacity={0.6} />
              <Area type="monotone" dataKey="unserved" stackId="1" name="Unserved" stroke="#ef4444" fill="#ef4444" fillOpacity={0.7} />
              <Line type="monotone" dataKey="demandPlusCharge" name="Demand+Ch" stroke="#f8fafc" strokeWidth={1.8} dot={false} />
              <ReferenceLine x={activeStep.hour_label} stroke="#38bdf8" strokeWidth={1.5} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Zone-Level Demand Chart */}
      <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-4">
        <div className="mb-3">
          <h2 className="text-sm font-semibold text-slate-100">Zone-Level Demand</h2>
          <p className="text-xs text-slate-400">Stacked 15-minute load profiles across Zones A–E (kW).</p>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={zoneData} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#182744" />
              <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 10 }} interval={11} />
              <YAxis tick={{ fill: '#64748b', fontSize: 10 }} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0b1324', border: '1px solid #1d3258', fontSize: 11 }}
              />
              <Legend wrapperStyle={{ fontSize: 10 }} />
              <Area type="monotone" dataKey="E" stackId="1" name={`E: ${ZONE_SHORT_NAMES.E_ADMIN_SAFETY}`} stroke={ZONE_COLORS.E_ADMIN_SAFETY} fill={ZONE_COLORS.E_ADMIN_SAFETY} fillOpacity={0.7} />
              <Area type="monotone" dataKey="B" stackId="1" name={`B: ${ZONE_SHORT_NAMES.B_FOOD_BEVERAGE}`} stroke={ZONE_COLORS.B_FOOD_BEVERAGE} fill={ZONE_COLORS.B_FOOD_BEVERAGE} fillOpacity={0.65} />
              <Area type="monotone" dataKey="A" stackId="1" name={`A: ${ZONE_SHORT_NAMES.A_HEATED_TENTS}`} stroke={ZONE_COLORS.A_HEATED_TENTS} fill={ZONE_COLORS.A_HEATED_TENTS} fillOpacity={0.65} />
              <Area type="monotone" dataKey="D" stackId="1" name={`D: ${ZONE_SHORT_NAMES.D_ENTERTAINMENT_STAGE}`} stroke={ZONE_COLORS.D_ENTERTAINMENT_STAGE} fill={ZONE_COLORS.D_ENTERTAINMENT_STAGE} fillOpacity={0.6} />
              <Area type="monotone" dataKey="C" stackId="1" name={`C: ${ZONE_SHORT_NAMES.C_DECORATIVE_LIGHTING}`} stroke={ZONE_COLORS.C_DECORATIVE_LIGHTING} fill={ZONE_COLORS.C_DECORATIVE_LIGHTING} fillOpacity={0.55} />
              <ReferenceLine x={activeStep.hour_label} stroke="#38bdf8" strokeWidth={1.5} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Operational Alerts Panel */}
      <div className="flex flex-col rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 xl:col-span-3">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Operational Alerts</h2>
            <p className="text-xs text-slate-400">Active interval: {activeStep.hour_label}</p>
          </div>
          <span className="rounded-full border border-frost-700 bg-frost-950 px-2 py-0.5 text-[10px] font-semibold text-slate-300 tabular-nums">
            {alerts.length}
          </span>
        </div>

        <div className="flex-1 space-y-2 overflow-y-auto pr-1">
          {alerts.map((alert) => {
            const Icon =
              alert.severity === 'critical'
                ? AlertTriangle
                : alert.severity === 'warning'
                  ? AlertTriangle
                  : alert.id === 'healthy'
                    ? CheckCircle2
                    : Info;
            const styles =
              alert.severity === 'critical'
                ? 'border-rose-500/40 bg-rose-950/40 text-rose-100'
                : alert.severity === 'warning'
                  ? 'border-amber-500/40 bg-amber-950/35 text-amber-100'
                  : 'border-frost-700 bg-frost-950/60 text-slate-200';
            const iconColor =
              alert.severity === 'critical'
                ? 'text-rose-400'
                : alert.severity === 'warning'
                  ? 'text-amber-400'
                  : 'text-emerald-400';

            return (
              <div key={alert.id} className={`rounded-lg border p-2.5 text-xs ${styles}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <Icon className={`h-3.5 w-3.5 shrink-0 ${iconColor}`} />
                    <span>{alert.title}</span>
                  </div>
                  {alert.metric && (
                    <span className="shrink-0 font-mono text-[10px] opacity-85 tabular-nums">
                      {alert.metric}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-[11px] opacity-80">{alert.message}</p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
