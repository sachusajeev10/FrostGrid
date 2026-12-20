import { BatteryCharging, Cpu, Flame, Layers, Sun, Zap } from 'lucide-react';
import type {
  BusStepState,
  FestivalConfig,
  LoadCriticality,
  SelectedEntity,
} from '../types/frostgrid';
import { ZONE_SHORT_NAMES, formatKw, formatPct } from '../utils/alerts';

interface InspectorPanelProps {
  config: FestivalConfig;
  activeStep: BusStepState;
  selected: SelectedEntity;
  onSelect: (entity: SelectedEntity) => void;
}

const CRIT_BADGE_STYLES: Record<LoadCriticality, string> = {
  CRITICAL: 'border-rose-500/40 bg-rose-500/15 text-rose-200',
  ESSENTIAL: 'border-amber-500/40 bg-amber-500/15 text-amber-200',
  FLEXIBLE: 'border-sky-500/40 bg-sky-500/15 text-sky-200',
  DISCRETIONARY: 'border-purple-500/40 bg-purple-500/15 text-purple-200',
};

export function InspectorPanel({ config, activeStep, selected, onSelect }: InspectorPanelProps) {
  if (selected.kind === 'ZONE') {
    const zone = config.zones.find((z) => z.zone_id === selected.zoneId);
    if (!zone) return null;
    const loads = config.loads.filter((l) => l.zone_id === zone.zone_id);
    const zDem = activeStep.zone_demand_kw[zone.zone_id] ?? 0;
    const zSrv = activeStep.zone_served_kw[zone.zone_id] ?? 0;
    const zCrt = activeStep.zone_curtailed_kw[zone.zone_id] ?? 0;
    const zUnsv = activeStep.zone_unserved_kw[zone.zone_id] ?? 0;

    return (
      <div className="flex h-full flex-col rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
        <div className="flex items-start justify-between gap-2 border-b border-frost-800 pb-3">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-sky-300">
              Zone {zone.code} Inspector
            </span>
            <h3 className="text-base font-semibold text-slate-50">{zone.name}</h3>
            <p className="mt-1 text-xs text-slate-400">{zone.description}</p>
          </div>
          <Layers className="h-5 w-5 shrink-0 text-sky-400" />
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2 text-xs tabular-nums">
          <MiniStat label="Demand" value={formatKw(zDem)} />
          <MiniStat label="Served" value={formatKw(zSrv)} tone="ok" />
          <MiniStat label="Curtailed" value={formatKw(zCrt)} tone={zCrt > 0 ? 'warn' : 'muted'} />
          <MiniStat label="Unserved" value={formatKw(zUnsv)} tone={zUnsv > 0 ? 'bad' : 'muted'} />
        </div>

        <div className="mt-3 rounded-lg border border-frost-800 bg-frost-950/60 px-2.5 py-2 text-[11px] text-slate-300">
          <strong className="text-slate-200">Policy:</strong> {zone.target_priority_note}
        </div>

        <div className="mt-4 flex-1 space-y-2 overflow-y-auto">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Connected Loads ({loads.length}) — click to inspect
          </div>
          {loads.map((load) => {
            const alloc = activeStep.load_allocations.find((a) => a.load_id === load.load_id);
            return (
              <button
                key={load.load_id}
                type="button"
                onClick={() => onSelect({ kind: 'LOAD', loadId: load.load_id, zoneId: load.zone_id })}
                className="w-full rounded-lg border border-frost-800 bg-frost-850/90 p-2.5 text-left transition hover:border-sky-500/50 hover:bg-frost-800"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs font-medium text-slate-100">{load.name}</span>
                  <span
                    className={`shrink-0 rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase ${CRIT_BADGE_STYLES[load.criticality]}`}
                  >
                    {load.criticality}
                  </span>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400 tabular-nums">
                  <span>{load.load_id}</span>
                  <span className="text-slate-200">
                    {formatKw(alloc?.served_kw ?? 0)} / {formatKw(alloc?.demand_kw ?? 0)}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  if (selected.kind === 'LOAD') {
    const load = config.loads.find((l) => l.load_id === selected.loadId);
    const alloc = activeStep.load_allocations.find((a) => a.load_id === selected.loadId);
    if (!load || !alloc) return null;

    return (
      <div className="flex h-full flex-col rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
        <button
          type="button"
          onClick={() => onSelect({ kind: 'ZONE', zoneId: load.zone_id })}
          className="mb-2 self-start text-[11px] text-sky-300 hover:text-sky-200"
        >
          ← Back to {ZONE_SHORT_NAMES[load.zone_id]}
        </button>
        <div className="border-b border-frost-800 pb-3">
          <div className="flex items-center gap-2">
            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${CRIT_BADGE_STYLES[load.criticality]}`}>
              {load.criticality} (Rank {load.priority_rank})
            </span>
            <span className="text-[11px] text-slate-400">{load.sheddable ? 'Sheddable' : 'Protected'}</span>
          </div>
          <h3 className="mt-2 text-base font-semibold text-slate-50">{load.name}</h3>
          <p className="mt-1 text-xs text-slate-400">{load.description}</p>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2 text-xs tabular-nums">
          <MiniStat label="Current Demand" value={formatKw(alloc.demand_kw)} />
          <MiniStat label="Served Now" value={formatKw(alloc.served_kw)} tone="ok" />
          <MiniStat label="Curtailed" value={formatKw(alloc.flexible_curtailed_kw)} tone={alloc.flexible_curtailed_kw > 0 ? 'warn' : 'muted'} />
          <MiniStat label="Unserved" value={formatKw(alloc.unserved_kw)} tone={alloc.unserved_kw > 0 ? 'bad' : 'muted'} />
        </div>

        <dl className="mt-4 space-y-2 text-xs">
          <SpecRow label="Asset ID" value={load.load_id} />
          <SpecRow label="Rated Peak" value={formatKw(load.rated_peak_kw)} />
          <SpecRow label="Base Load" value={formatKw(load.base_load_kw)} />
          <SpecRow label="Temp Sensitivity" value={`${load.temp_sensitivity_kw_per_c} kW/°C (< ${load.temp_reference_c}°C)`} />
          <SpecRow label="Occupancy Share" value={formatPct(load.occupancy_sensitivity_fraction)} />
          <SpecRow label="Schedule" value={load.operating_hours_label} />
        </dl>
      </div>
    );
  }

  // Supply / Storage / Bus Asset inspector
  const { id } = selected;
  if (id === config.generator.asset_id) {
    const gen = config.generator;
    const util = activeStep.generator_available_kw > 0 ? activeStep.generator_output_kw / activeStep.generator_available_kw : 0;
    return (
      <AssetCard
        icon={<Flame className="h-5 w-5 text-amber-400" />}
        tag="GENERATOR ASSET"
        name={gen.name}
        id={gen.asset_id}
        stats={[
          { label: 'Output Now', value: formatKw(activeStep.generator_output_kw), tone: 'ok' },
          { label: 'Available Cap', value: formatKw(activeStep.generator_available_kw) },
          { label: 'Utilization', value: formatPct(util), tone: util >= 0.85 ? 'warn' : 'ok' },
          { label: 'Interval Fuel', value: `${activeStep.generator_fuel_l.toFixed(2)} L` },
        ]}
        specs={[
          { label: 'Status', value: activeStep.generator_online ? 'ONLINE' : activeStep.generator_available_kw === 0 ? 'UNAVAILABLE' : 'STANDBY' },
          { label: 'Rated Power', value: formatKw(gen.rated_power_kw) },
          { label: 'Min Stable Load', value: formatKw(gen.min_stable_load_kw) },
          { label: 'Fuel Proxy', value: `${gen.fuel_rate_l_per_kwh} L/kWh + ${gen.no_load_fuel_l_per_hr} L/h` },
          { label: 'Startup Delay', value: `${gen.startup_delay_steps * 15} min` },
        ]}
      />
    );
  }

  if (id === config.solar_pv.asset_id) {
    const pv = config.solar_pv;
    return (
      <AssetCard
        icon={<Sun className="h-5 w-5 text-sky-400" />}
        tag="SOLAR PV ASSET"
        name={pv.name}
        id={pv.asset_id}
        stats={[
          { label: 'AC Used Now', value: formatKw(activeStep.pv_used_kw), tone: 'ok' },
          { label: 'AC Available', value: formatKw(activeStep.pv_available_kw) },
          { label: 'Curtailed', value: formatKw(activeStep.pv_curtailment_kw), tone: activeStep.pv_curtailment_kw > 0 ? 'warn' : 'muted' },
          { label: 'Irradiance', value: `${activeStep.effective_irradiance_wm2.toFixed(0)} W/m²` },
        ]}
        specs={[
          { label: 'DC Nameplate', value: `${pv.nameplate_kwp.toFixed(1)} kWp` },
          { label: 'Inverter Max', value: formatKw(pv.inverter_max_kw) },
          { label: 'Temp Coefficient', value: `-${(pv.temp_derating_per_c * 100).toFixed(2)}%/°C` },
          { label: 'System Factor', value: formatPct(pv.system_loss_factor) },
          { label: 'Ambient Temp', value: `${activeStep.ambient_temp_c.toFixed(1)} °C` },
        ]}
      />
    );
  }

  if (id === config.battery.asset_id) {
    const bat = config.battery;
    const mode = activeStep.battery_charge_kw > 0.1 ? 'CHARGING' : activeStep.battery_discharge_kw > 0.1 ? 'DISCHARGING' : 'IDLE';
    return (
      <AssetCard
        icon={<BatteryCharging className="h-5 w-5 text-emerald-400" />}
        tag="BATTERY STORAGE (BESS)"
        name={bat.name}
        id={bat.asset_id}
        stats={[
          { label: 'SOC (End)', value: formatPct(activeStep.battery_soc_end_fraction), tone: activeStep.battery_soc_end_fraction - bat.soc_min_fraction <= 0.05 ? 'warn' : 'ok' },
          { label: 'Energy Stored', value: `${activeStep.battery_energy_end_kwh.toFixed(1)} kWh` },
          { label: 'Charge / Disch', value: activeStep.battery_charge_kw > 0 ? `+${activeStep.battery_charge_kw.toFixed(1)} kW` : `-${activeStep.battery_discharge_kw.toFixed(1)} kW` },
          { label: 'Conv. Losses', value: formatKw(activeStep.battery_loss_kw) },
        ]}
        specs={[
          { label: 'Operating Mode', value: mode },
          { label: 'Usable Capacity', value: `${bat.usable_capacity_kwh.toFixed(1)} kWh` },
          { label: 'Power Limits', value: `${bat.max_charge_kw} kW ch / ${bat.max_discharge_kw} kW dis` },
          { label: 'Efficiencies', value: `${formatPct(bat.charge_efficiency)} ch / ${formatPct(bat.discharge_efficiency)} dis` },
          { label: 'SOC Window', value: `${formatPct(bat.soc_min_fraction)} – ${formatPct(bat.soc_max_fraction)}` },
        ]}
      />
    );
  }

  return (
    <AssetCard
      icon={<Cpu className="h-5 w-5 text-sky-400" />}
      tag="AGGREGATED BUS"
      name={config.bus.name}
      id={config.bus.asset_id}
      stats={[
        { label: 'Throughput', value: formatKw(activeStep.bus_throughput_kw), tone: 'ok' },
        { label: 'Bus Rating', value: formatKw(config.bus.max_throughput_kw) },
        { label: 'Overload', value: formatKw(activeStep.bus_overload_kw), tone: activeStep.bus_overload_kw > 0 ? 'bad' : 'muted' },
        { label: 'Residual', value: `${activeStep.balance_residual_kw.toExponential(1)} kW` },
      ]}
      specs={[
        { label: 'Ref Voltage', value: `${config.bus.nominal_voltage_v} V (display label only)` },
        { label: 'Model Type', value: 'Single-bus active power balance' },
        { label: 'Time Step', value: `${config.dt_hours * 60} min` },
        { label: 'Connected Zones', value: `${config.zones.length} zones / ${config.loads.length} loads` },
      ]}
    />
  );
}

function AssetCard({
  icon,
  tag,
  name,
  id,
  stats,
  specs,
}: {
  icon: React.ReactNode;
  tag: string;
  name: string;
  id: string;
  stats: Array<{ label: string; value: string; tone?: 'ok' | 'warn' | 'bad' | 'muted' }>;
  specs: Array<{ label: string; value: string }>;
}) {
  return (
    <div className="flex h-full flex-col rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
      <div className="flex items-start justify-between gap-2 border-b border-frost-800 pb-3">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wider text-sky-300">{tag}</span>
          <h3 className="text-base font-semibold text-slate-50">{name}</h3>
          <p className="mt-0.5 font-mono text-[11px] text-slate-400">{id}</p>
        </div>
        {icon}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-xs tabular-nums">
        {stats.map((s) => (
          <MiniStat key={s.label} label={s.label} value={s.value} tone={s.tone} />
        ))}
      </div>
      <dl className="mt-4 space-y-2 text-xs">
        {specs.map((sp) => (
          <SpecRow key={sp.label} label={sp.label} value={sp.value} />
        ))}
      </dl>
      <div className="mt-auto flex items-center gap-1.5 pt-4 text-[11px] text-slate-500">
        <Zap className="h-3 w-3" />
        Values sourced directly from backend simulation interval.
      </div>
    </div>
  );
}

function MiniStat({
  label,
  value,
  tone = 'muted',
}: {
  label: string;
  value: string;
  tone?: 'ok' | 'warn' | 'bad' | 'muted';
}) {
  const cls =
    tone === 'ok'
      ? 'text-emerald-300'
      : tone === 'warn'
        ? 'text-amber-300'
        : tone === 'bad'
          ? 'text-rose-300'
          : 'text-slate-100';
  return (
    <div className="rounded-lg border border-frost-800 bg-frost-950/70 p-2">
      <div className="text-[10px] text-slate-400">{label}</div>
      <div className={`mt-0.5 font-semibold ${cls}`}>{value}</div>
    </div>
  );
}

function SpecRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-frost-800/60 pb-1.5">
      <dt className="text-slate-400">{label}</dt>
      <dd className="text-right font-medium text-slate-200 tabular-nums">{value}</dd>
    </div>
  );
}
