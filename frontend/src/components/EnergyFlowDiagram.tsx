import type { BusStepState, FestivalConfig, SelectedEntity } from '../types/frostgrid';
import { ZONE_SHORT_NAMES, formatKw, formatPct } from '../utils/alerts';

interface EnergyFlowDiagramProps {
  config: FestivalConfig;
  activeStep: BusStepState;
  selected: SelectedEntity;
  onSelect: (entity: SelectedEntity) => void;
}

export function EnergyFlowDiagram({
  config,
  activeStep,
  selected,
  onSelect,
}: EnergyFlowDiagramProps) {
  const genKw = activeStep.generator_output_kw;
  const pvKw = activeStep.pv_used_kw;
  const batChKw = activeStep.battery_charge_kw;
  const batDisKw = activeStep.battery_discharge_kw;
  const batFlowActive = batChKw > 0.1 || batDisKw > 0.1;

  const zonePositions = [42, 108, 174, 240, 306];

  return (
    <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Live Energy-Flow Diagram</h2>
          <p className="text-xs text-slate-400">
            Active power transfers (kW) across the aggregated distribution bus at {activeStep.hour_label}.
          </p>
        </div>
        <span className="rounded border border-frost-700 bg-frost-950 px-2 py-0.5 font-mono text-[11px] text-slate-300 tabular-nums">
          Residual: {activeStep.balance_residual_kw.toExponential(1)} kW
        </span>
      </div>

      <svg
        viewBox="0 0 700 356"
        className="w-full rounded-lg border border-frost-800 bg-frost-950"
        role="img"
        aria-label="Real-time energy flow diagram from generator, solar PV, and battery to five zones"
      >
        {/* Supply -> Bus lines */}
        <path
          d="M 192 78 L 285 78 L 285 152 L 320 152"
          fill="none"
          stroke={genKw > 0.1 ? '#f59e0b' : '#233554'}
          strokeWidth={genKw > 0.1 ? 3 : 1.5}
          className={genKw > 0.1 ? 'energy-flow-active' : undefined}
        />
        <path
          d="M 192 178 L 320 178"
          fill="none"
          stroke={pvKw > 0.1 ? '#38bdf8' : '#233554'}
          strokeWidth={pvKw > 0.1 ? 3 : 1.5}
          className={pvKw > 0.1 ? 'energy-flow-active' : undefined}
        />
        <path
          d="M 192 278 L 285 278 L 285 204 L 320 204"
          fill="none"
          stroke={batChKw > 0.1 ? '#10b981' : batDisKw > 0.1 ? '#818cf8' : '#233554'}
          strokeWidth={batFlowActive ? 3 : 1.5}
          className={
            batDisKw > 0.1
              ? 'energy-flow-active'
              : batChKw > 0.1
                ? 'energy-flow-reverse'
                : undefined
          }
        />

        {/* Flow value badges on supply side */}
        <FlowTag x={238} y={62} text={formatKw(genKw)} color="#f59e0b" />
        <FlowTag x={256} y={162} text={formatKw(pvKw)} color="#38bdf8" />
        <FlowTag
          x={238}
          y={296}
          text={
            batChKw > 0.1
              ? `← ${formatKw(batChKw)}`
              : batDisKw > 0.1
                ? `→ ${formatKw(batDisKw)}`
                : '0.0 kW'
          }
          color={batChKw > 0.1 ? '#10b981' : batDisKw > 0.1 ? '#818cf8' : '#64748b'}
        />

        {/* Bus -> Zone feeder lines */}
        {config.zones.map((zone, idx) => {
          const cy = zonePositions[idx];
          const srv = activeStep.zone_served_kw[zone.zone_id] ?? 0;
          const curt = activeStep.zone_curtailed_kw[zone.zone_id] ?? 0;
          const unsv = activeStep.zone_unserved_kw[zone.zone_id] ?? 0;
          const stroke = unsv > 1e-4 ? '#ef4444' : curt > 1e-4 ? '#f59e0b' : srv > 0.1 ? '#38bdf8' : '#233554';

          return (
            <g key={zone.zone_id}>
              <path
                d={`M 392 ${144 + idx * 17} L 456 ${144 + idx * 17} L 456 ${cy} L 502 ${cy}`}
                fill="none"
                stroke={stroke}
                strokeWidth={srv > 0.1 ? 2.2 : 1.3}
                className={srv > 0.1 ? 'energy-flow-active' : undefined}
              />
              <g
                className="cursor-pointer"
                onClick={() => onSelect({ kind: 'ZONE', zoneId: zone.zone_id })}
                role="button"
                tabIndex={0}
                aria-label={`Inspect Zone ${zone.code} energy flow`}
              >
                <rect
                  x={502}
                  y={cy - 22}
                  width={176}
                  height={44}
                  rx={8}
                  fill={selected.kind === 'ZONE' && selected.zoneId === zone.zone_id ? '#122645' : '#0e1b33'}
                  stroke={
                    selected.kind === 'ZONE' && selected.zoneId === zone.zone_id
                      ? '#38bdf8'
                      : stroke
                  }
                  strokeWidth={1.5}
                />
                <text x={514} y={cy - 5} fill="#cbd5e1" fontSize="10.5" fontWeight="600">
                  {zone.code}. {ZONE_SHORT_NAMES[zone.zone_id]}
                </text>
                <text x={514} y={cy + 12} fill="#f8fafc" fontSize="11.5" fontWeight="700" className="tabular-nums">
                  {formatKw(srv)}
                </text>
                {(curt > 1e-4 || unsv > 1e-4) && (
                  <text
                    x={668}
                    y={cy + 12}
                    textAnchor="end"
                    fill={unsv > 1e-4 ? '#f87171' : '#fbbf24'}
                    fontSize="9.5"
                    fontWeight="700"
                    className="tabular-nums"
                  >
                    {unsv > 1e-4 ? `-${unsv.toFixed(1)} U` : `-${curt.toFixed(1)} C`}
                  </text>
                )}
              </g>
            </g>
          );
        })}

        {/* Left supply asset boxes */}
        <SourceNode
          x={22}
          y={46}
          w={170}
          h={64}
          title="PRIMARY GENERATOR"
          sub={activeStep.generator_available_kw <= 0 ? 'OUTAGE' : activeStep.generator_online ? 'Online' : 'Standby'}
          value={formatKw(genKw)}
          meta={`Cap: ${activeStep.generator_available_kw.toFixed(0)} kW`}
          accent={activeStep.generator_available_kw <= 0 ? '#ef4444' : '#f59e0b'}
          selected={selected.kind === 'ASSET' && selected.id === config.generator.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.generator.asset_id })}
        />
        <SourceNode
          x={22}
          y={146}
          w={170}
          h={64}
          title="SOLAR PV ARRAY"
          sub={`Avail: ${formatKw(activeStep.pv_available_kw)}`}
          value={formatKw(pvKw)}
          meta={`Curt: ${activeStep.pv_curtailment_kw.toFixed(1)} kW`}
          accent="#38bdf8"
          selected={selected.kind === 'ASSET' && selected.id === config.solar_pv.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.solar_pv.asset_id })}
        />
        <SourceNode
          x={22}
          y={246}
          w={170}
          h={64}
          title="BATTERY (BESS)"
          sub={batChKw > 0.1 ? 'Charging' : batDisKw > 0.1 ? 'Discharging' : 'Idle'}
          value={formatPct(activeStep.battery_soc_end_fraction)}
          meta={`${activeStep.battery_energy_end_kwh.toFixed(0)} kWh stored`}
          accent="#10b981"
          selected={selected.kind === 'ASSET' && selected.id === config.battery.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.battery.asset_id })}
        />

        {/* Central Aggregated Bus */}
        <g
          className="cursor-pointer"
          onClick={() => onSelect({ kind: 'ASSET', id: config.bus.asset_id })}
          role="button"
          tabIndex={0}
        >
          <rect
            x={320}
            y={122}
            width={72}
            height={112}
            rx={10}
            fill={selected.kind === 'ASSET' && selected.id === config.bus.asset_id ? '#163059' : '#0f1e38'}
            stroke={activeStep.bus_overload_kw > 0 ? '#ef4444' : '#818cf8'}
            strokeWidth={selected.kind === 'ASSET' && selected.id === config.bus.asset_id ? 2.5 : 1.8}
          />
          <text x={356} y={148} textAnchor="middle" fill="#a5b4fc" fontSize="9.5" fontWeight="700">
            BUS
          </text>
          <text x={356} y={176} textAnchor="middle" fill="#f8fafc" fontSize="13" fontWeight="700" className="tabular-nums">
            {activeStep.bus_throughput_kw.toFixed(0)}
          </text>
          <text x={356} y={191} textAnchor="middle" fill="#94a3b8" fontSize="9.5">
            kW
          </text>
          <text x={356} y={214} textAnchor="middle" fill="#64748b" fontSize="8.5">
            /{config.bus.max_throughput_kw} kW
          </text>
        </g>

        {/* Bottom shortage banner inside SVG if active */}
        {(activeStep.flexible_curtailment_kw > 1e-4 || activeStep.total_unserved_kw > 1e-4) && (
          <g>
            <rect x={22} y={322} width={456} height={24} rx={5} fill="#3f1722" stroke="#ef4444" strokeWidth="0.8" />
            <text x={250} y={338} textAnchor="middle" fill="#fecaca" fontSize="10" fontWeight="600">
              Curtailment: {formatKw(activeStep.flexible_curtailment_kw)} · Unserved (ESS+CRIT):{' '}
              {formatKw(activeStep.total_unserved_kw)}
            </text>
          </g>
        )}
      </svg>
    </div>
  );
}

function SourceNode({
  x,
  y,
  w,
  h,
  title,
  sub,
  value,
  meta,
  accent,
  selected,
  onClick,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  sub: string;
  value: string;
  meta: string;
  accent: string;
  selected: boolean;
  onClick: () => void;
}) {
  return (
    <g className="cursor-pointer" onClick={onClick} role="button" tabIndex={0}>
      <rect
        x={x}
        y={y}
        width={w}
        height={h}
        rx={9}
        fill={selected ? '#122645' : '#0e1b33'}
        stroke={selected ? '#e0f2fe' : accent}
        strokeWidth={selected ? 2.2 : 1.5}
      />
      <text x={x + 12} y={y + 18} fill={accent} fontSize="9.5" fontWeight="700" letterSpacing="0.5">
        {title}
      </text>
      <text x={x + 12} y={y + 39} fill="#f8fafc" fontSize="15" fontWeight="700" className="tabular-nums">
        {value}
      </text>
      <text x={x + w - 10} y={y + 39} textAnchor="end" fill="#94a3b8" fontSize="9.5">
        {sub}
      </text>
      <text x={x + 12} y={y + 54} fill="#64748b" fontSize="9.5">
        {meta}
      </text>
    </g>
  );
}

function FlowTag({ x, y, text, color }: { x: number; y: number; text: string; color: string }) {
  return (
    <text x={x} y={y} textAnchor="middle" fill={color} fontSize="10" fontWeight="700" className="tabular-nums">
      {text}
    </text>
  );
}
