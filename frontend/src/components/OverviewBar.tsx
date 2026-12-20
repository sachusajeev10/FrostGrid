import { Activity, BatteryCharging, Cpu, Flame, ShieldCheck, Snowflake, Zap } from 'lucide-react';
import type { BusStepState, DispatchMode, FestivalConfig, SimulationResult } from '../types/frostgrid';
import { formatKw, formatKwh, formatPct } from '../utils/alerts';

interface OverviewBarProps {
  config: FestivalConfig;
  simulation: SimulationResult;
  activeStep: BusStepState;
  dispatchMode: DispatchMode;
  loadingMode: boolean;
  onDispatchModeChange: (mode: DispatchMode) => void;
}

export function OverviewBar({
  config,
  simulation,
  activeStep,
  dispatchMode,
  loadingMode,
  onDispatchModeChange,
}: OverviewBarProps) {
  const { kpis } = simulation;
  const criticalOk = kpis.critical_unserved_kwh <= 1e-4;
  const residualOk = kpis.max_abs_balance_residual_kw <= 1e-6;

  return (
    <header className="space-y-4">
      <div className="flex flex-col gap-4 rounded-xl border border-frost-700/80 bg-frost-900/90 p-4 shadow-lg lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-sky-400/30 bg-sky-500/10 text-sky-300">
            <Snowflake className="h-6 w-6" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-slate-50">FrostGrid</h1>
              <span className="rounded-full border border-sky-400/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wider text-sky-300">
                Digital Twin
              </span>
              <span className="rounded-full border border-amber-400/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wider text-amber-300">
                Synthetic Data · Simulated Result
              </span>
            </div>
            <p className="mt-0.5 text-sm text-slate-400">
              {config.name} — <span className="text-slate-300">Predict. Stress-test. Optimise. Recover.</span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-lg border border-frost-700 bg-frost-950 p-1">
            <button
              type="button"
              disabled={loadingMode}
              onClick={() => onDispatchModeChange('RULE_BASED')}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                dispatchMode === 'RULE_BASED'
                  ? 'bg-sky-500/20 text-sky-200 ring-1 ring-sky-400/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Rule-Based Baseline
            </button>
            <button
              type="button"
              disabled={loadingMode}
              onClick={() => onDispatchModeChange('OPTIMISED_LP')}
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                dispatchMode === 'OPTIMISED_LP'
                  ? 'bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Cpu className="h-3.5 w-3.5" />
              {loadingMode && dispatchMode !== 'OPTIMISED_LP' ? 'Solving...' : 'SciPy LP Optimised'}
            </button>
          </div>
        </div>
      </div>

      {/* Headline KPI strip */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <KpiCard
          icon={<Zap className="h-4 w-4 text-sky-400" />}
          label="Active Demand"
          value={formatKw(activeStep.total_demand_kw)}
          sub={`24h: ${formatKwh(kpis.total_demand_kwh)}`}
        />
        <KpiCard
          icon={<Activity className="h-4 w-4 text-amber-400" />}
          label="Generator Output"
          value={formatKw(activeStep.generator_output_kw)}
          sub={`Peak: ${formatPct(kpis.generator_peak_utilization_fraction)} cap`}
        />
        <KpiCard
          icon={<BatteryCharging className="h-4 w-4 text-emerald-400" />}
          label="Battery SOC"
          value={formatPct(activeStep.battery_soc_end_fraction)}
          sub={`${activeStep.battery_energy_end_kwh.toFixed(0)} / ${config.battery.usable_capacity_kwh.toFixed(0)} kWh`}
        />
        <KpiCard
          icon={<ShieldCheck className={`h-4 w-4 ${criticalOk ? 'text-emerald-400' : 'text-rose-400'}`} />}
          label="Critical Coverage"
          value={formatPct(kpis.critical_service_fraction)}
          sub={`Unserved: ${formatKwh(kpis.critical_unserved_kwh)}`}
          accent={criticalOk ? 'normal' : 'danger'}
        />
        <KpiCard
          icon={<Flame className="h-4 w-4 text-orange-400" />}
          label="Heating Load"
          value={formatKw(activeStep.heating_demand_kw)}
          sub={`24h: ${formatKwh(kpis.heating_demand_kwh)}`}
        />
        <KpiCard
          icon={<ShieldCheck className={`h-4 w-4 ${residualOk ? 'text-sky-400' : 'text-rose-400'}`} />}
          label="Balance Check"
          value={residualOk ? 'VERIFIED' : 'ALERT'}
          sub={`|r| ≤ ${kpis.max_abs_balance_residual_kw.toExponential(1)} kW`}
          accent={residualOk ? 'normal' : 'danger'}
        />
      </div>
    </header>
  );
}

interface KpiCardProps {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub: string;
  accent?: 'normal' | 'danger';
}

function KpiCard({ icon, label, value, sub, accent = 'normal' }: KpiCardProps) {
  return (
    <div
      className={`rounded-xl border p-3.5 ${
        accent === 'danger'
          ? 'border-rose-500/40 bg-rose-950/30'
          : 'border-frost-700/80 bg-frost-900/80'
      }`}
    >
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>{label}</span>
        {icon}
      </div>
      <div className="tabular-nums mt-1.5 text-lg font-semibold text-slate-50">{value}</div>
      <div className="tabular-nums mt-0.5 text-[11px] text-slate-400">{sub}</div>
    </div>
  );
}
