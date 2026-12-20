import type { BusStepState, FestivalConfig, SelectedEntity, ZoneId } from '../types/frostgrid';
import { ZONE_SHORT_NAMES, formatKw, formatPct } from '../utils/alerts';

interface FestivalMapProps {
  config: FestivalConfig;
  activeStep: BusStepState;
  selected: SelectedEntity;
  onSelect: (entity: SelectedEntity) => void;
}

interface ZoneLayout {
  zoneId: ZoneId;
  x: number;
  y: number;
  w: number;
  h: number;
  code: string;
}

const ZONE_LAYOUTS: ZoneLayout[] = [
  { zoneId: 'A_HEATED_TENTS', x: 32, y: 122, w: 196, h: 120, code: 'A' },
  { zoneId: 'B_FOOD_BEVERAGE', x: 252, y: 122, w: 204, h: 120, code: 'B' },
  { zoneId: 'C_DECORATIVE_LIGHTING', x: 480, y: 122, w: 188, h: 120, code: 'C' },
  { zoneId: 'D_ENTERTAINMENT_STAGE', x: 108, y: 274, w: 244, h: 112, code: 'D' },
  { zoneId: 'E_ADMIN_SAFETY', x: 382, y: 274, w: 230, h: 112, code: 'E' },
];

export function FestivalMap({ config, activeStep, selected, onSelect }: FestivalMapProps) {
  const genOnline = activeStep.generator_online;
  const genUnavailable = activeStep.generator_available_kw <= 1e-4;
  const batSoc = activeStep.battery_soc_end_fraction;
  const batMode =
    activeStep.battery_charge_kw > 0.1
      ? 'CH'
      : activeStep.battery_discharge_kw > 0.1
        ? 'DIS'
        : 'IDLE';

  return (
    <div className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Interactive 5-Zone Festival Map</h2>
          <p className="text-xs text-slate-400">
            Click any zone or energy asset to inspect live interval telemetry ({activeStep.hour_label}).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          <LegendDot color="#10b981" label="Nominal" />
          <LegendDot color="#f59e0b" label="Curtailed" />
          <LegendDot color="#ef4444" label="Unserved" />
        </div>
      </div>

      <svg
        viewBox="0 0 700 412"
        className="w-full rounded-lg border border-frost-800 bg-frost-950"
        role="img"
        aria-label="Interactive five-zone Christmas market site map"
      >
        <defs>
          <pattern id="frostGridPattern" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#13213d" strokeWidth="0.7" />
          </pattern>
        </defs>

        {/* Ground grid */}
        <rect x="0" y="0" width="700" height="412" fill="url(#frostGridPattern)" />

        {/* Subtle market walkways */}
        <rect x="20" y="250" width="660" height="16" rx="4" fill="#0f1a30" />
        <rect x="234" y="106" width="12" height="160" rx="3" fill="#0f1a30" />
        <rect x="462" y="106" width="12" height="160" rx="3" fill="#0f1a30" />

        {/* Utility / Generation Yard Header */}
        <rect x="28" y="14" width="644" height="78" rx="10" fill="#0b1528" stroke="#1d3258" strokeDasharray="4 4" />
        <text x="42" y="30" fill="#64748b" fontSize="10" fontWeight="600" letterSpacing="1">
          ENERGY UTILITY YARD &amp; MAIN DISTRIBUTION BUS
        </text>

        {/* Feeder lines from yard to bus to walkways */}
        <line x1="176" y1="62" x2="496" y2="62" stroke="#1d3258" strokeWidth="2.5" />
        <line x1="350" y1="78" x2="350" y2="112" stroke="#38bdf8" strokeWidth="2" strokeOpacity="0.6" />
        <line x1="130" y1="106" x2="574" y2="106" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />
        <line x1="130" y1="106" x2="130" y2="122" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />
        <line x1="354" y1="106" x2="354" y2="122" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />
        <line x1="574" y1="106" x2="574" y2="122" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />
        <line x1="230" y1="258" x2="230" y2="274" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />
        <line x1="497" y1="258" x2="497" y2="274" stroke="#38bdf8" strokeWidth="1.5" strokeOpacity="0.45" />

        {/* Generator node */}
        <MapAssetNode
          x={46}
          y={38}
          w={144}
          h={46}
          label="GENERATOR"
          value={formatKw(activeStep.generator_output_kw)}
          sub={genUnavailable ? 'FAULT' : genOnline ? 'ONLINE' : 'STANDBY'}
          accent={genUnavailable ? '#ef4444' : genOnline ? '#f59e0b' : '#64748b'}
          isSelected={selected.kind === 'ASSET' && selected.id === config.generator.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.generator.asset_id })}
        />

        {/* Solar PV node */}
        <MapAssetNode
          x={208}
          y={38}
          w={128}
          h={46}
          label="SOLAR PV"
          value={formatKw(activeStep.pv_used_kw)}
          sub={`${activeStep.effective_irradiance_wm2.toFixed(0)} W/m²`}
          accent="#38bdf8"
          isSelected={selected.kind === 'ASSET' && selected.id === config.solar_pv.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.solar_pv.asset_id })}
        />

        {/* Main Bus node */}
        <MapAssetNode
          x={354}
          y={38}
          w={128}
          h={46}
          label="MAIN BUS"
          value={formatKw(activeStep.bus_throughput_kw)}
          sub={`${config.bus.max_throughput_kw} kW max`}
          accent={activeStep.bus_overload_kw > 0 ? '#ef4444' : '#818cf8'}
          isSelected={selected.kind === 'ASSET' && selected.id === config.bus.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.bus.asset_id })}
        />

        {/* Battery node */}
        <MapAssetNode
          x={500}
          y={38}
          w={154}
          h={46}
          label="BESS STORAGE"
          value={formatPct(batSoc)}
          sub={`${batMode} · ${activeStep.battery_energy_end_kwh.toFixed(0)} kWh`}
          accent={batSoc - config.battery.soc_min_fraction <= 0.05 ? '#f59e0b' : '#10b981'}
          isSelected={selected.kind === 'ASSET' && selected.id === config.battery.asset_id}
          onClick={() => onSelect({ kind: 'ASSET', id: config.battery.asset_id })}
        />

        {/* Five clickable festival zones */}
        {ZONE_LAYOUTS.map((zl) => {
          const dem = activeStep.zone_demand_kw[zl.zoneId] ?? 0;
          const srv = activeStep.zone_served_kw[zl.zoneId] ?? 0;
          const curt = activeStep.zone_curtailed_kw[zl.zoneId] ?? 0;
          const unsv = activeStep.zone_unserved_kw[zl.zoneId] ?? 0;
          const loadCount = config.loads.filter((l) => l.zone_id === zl.zoneId).length;
          const isSelected = selected.kind === 'ZONE' && selected.zoneId === zl.zoneId;
          const hasCrit = config.loads.some(
            (l) => l.zone_id === zl.zoneId && l.criticality === 'CRITICAL',
          );

          const statusColor = unsv > 1e-4 ? '#ef4444' : curt > 1e-4 ? '#f59e0b' : '#10b981';
          const fillColor =
            unsv > 1e-4
              ? '#2a1218'
              : curt > 1e-4
                ? '#271e10'
                : isSelected
                  ? '#122645'
                  : '#0e1b33';

          const statusText =
            unsv > 1e-4
              ? `UNSERVED ${formatKw(unsv)}`
              : curt > 1e-4
                ? `CURTAILED ${formatKw(curt)}`
                : 'NOMINAL';

          const servePct = dem > 1e-4 ? Math.min(100, (srv / dem) * 100) : 100;

          return (
            <g
              key={zl.zoneId}
              className="cursor-pointer"
              onClick={() => onSelect({ kind: 'ZONE', zoneId: zl.zoneId })}
              role="button"
              tabIndex={0}
              aria-label={`Select Zone ${zl.code} ${ZONE_SHORT_NAMES[zl.zoneId]}`}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelect({ kind: 'ZONE', zoneId: zl.zoneId });
                }
              }}
            >
              <rect
                x={zl.x}
                y={zl.y}
                width={zl.w}
                height={zl.h}
                rx={10}
                fill={fillColor}
                stroke={isSelected ? '#38bdf8' : statusColor}
                strokeWidth={isSelected ? 2.5 : 1.5}
              />

              {/* Zone code pill */}
              <rect x={zl.x + 12} y={zl.y + 12} width={28} height={22} rx={5} fill="#1d3258" />
              <text
                x={zl.x + 26}
                y={zl.y + 27}
                textAnchor="middle"
                fill="#e2e8f0"
                fontSize="12"
                fontWeight="700"
              >
                {zl.code}
              </text>

              {hasCrit && (
                <g>
                  <rect
                    x={zl.x + zl.w - 64}
                    y={zl.y + 12}
                    width={52}
                    height={18}
                    rx={4}
                    fill="#3f1722"
                    stroke="#ef4444"
                    strokeWidth="0.8"
                  />
                  <text
                    x={zl.x + zl.w - 38}
                    y={zl.y + 24}
                    textAnchor="middle"
                    fill="#fda4af"
                    fontSize="8.5"
                    fontWeight="700"
                  >
                    CRITICAL
                  </text>
                </g>
              )}

              <text
                x={zl.x + 12}
                y={zl.y + 52}
                fill="#f1f5f9"
                fontSize="13"
                fontWeight="600"
              >
                {ZONE_SHORT_NAMES[zl.zoneId]}
              </text>

              <text
                x={zl.x + 12}
                y={zl.y + 74}
                fill="#94a3b8"
                fontSize="11"
                className="tabular-nums"
              >
                {formatKw(srv)} / {formatKw(dem)}
              </text>

              {/* Progress bar */}
              <rect x={zl.x + 12} y={zl.y + 82} width={zl.w - 24} height={6} rx={3} fill="#070d1a" />
              <rect
                x={zl.x + 12}
                y={zl.y + 82}
                width={((zl.w - 24) * servePct) / 100}
                height={6}
                rx={3}
                fill={statusColor}
              />

              <text x={zl.x + 12} y={zl.y + 104} fill={statusColor} fontSize="9.5" fontWeight="700">
                {statusText}
              </text>
              <text
                x={zl.x + zl.w - 12}
                y={zl.y + 104}
                textAnchor="end"
                fill="#64748b"
                fontSize="9.5"
              >
                {loadCount} loads
              </text>
            </g>
          );
        })}

        {/* Site boundary caption */}
        <text x="350" y="403" textAnchor="middle" fill="#475569" fontSize="9.5" letterSpacing="0.8">
          SCHEMATIC SITE PLAN (NOT TO SCALE) · 12 REPRESENTATIVE LOADS · SINGLE-BUS ACTIVE-POWER MODEL
        </text>
      </svg>
    </div>
  );
}

function MapAssetNode({
  x,
  y,
  w,
  h,
  label,
  value,
  sub,
  accent,
  isSelected,
  onClick,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  label: string;
  value: string;
  sub: string;
  accent: string;
  isSelected: boolean;
  onClick: () => void;
}) {
  return (
    <g
      className="cursor-pointer"
      onClick={onClick}
      role="button"
      tabIndex={0}
      aria-label={`Select ${label}`}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick();
        }
      }}
    >
      <rect
        x={x}
        y={y}
        width={w}
        height={h}
        rx={8}
        fill={isSelected ? '#122645' : '#0e1b33'}
        stroke={isSelected ? '#e0f2fe' : accent}
        strokeWidth={isSelected ? 2.2 : 1.3}
      />
      <text x={x + 10} y={y + 16} fill={accent} fontSize="9" fontWeight="700" letterSpacing="0.6">
        {label}
      </text>
      <text x={x + 10} y={y + 34} fill="#f8fafc" fontSize="13" fontWeight="700" className="tabular-nums">
        {value}
      </text>
      <text x={x + w - 8} y={y + 34} textAnchor="end" fill="#94a3b8" fontSize="9.5">
        {sub}
      </text>
    </g>
  );
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} />
      {label}
    </span>
  );
}
