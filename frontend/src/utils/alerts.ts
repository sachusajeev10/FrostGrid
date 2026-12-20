/**
 * Pure operational alert derivation and formatting helpers driven exclusively
 * by verified backend simulation and optimisation outputs.
 */

import type {
  BindingConstraintNote,
  BusStepState,
  FestivalConfig,
  OperationalAlert,
  ZoneId,
} from '../types/frostgrid';

export const ZONE_SHORT_NAMES: Record<ZoneId, string> = {
  A_HEATED_TENTS: 'Heated Tents',
  B_FOOD_BEVERAGE: 'Food & Drink',
  C_DECORATIVE_LIGHTING: 'Decor Lighting',
  D_ENTERTAINMENT_STAGE: 'Main Stage',
  E_ADMIN_SAFETY: 'Admin & Safety',
};

export const ZONE_COLORS: Record<ZoneId, string> = {
  A_HEATED_TENTS: '#f97316',
  B_FOOD_BEVERAGE: '#eab308',
  C_DECORATIVE_LIGHTING: '#a855f7',
  D_ENTERTAINMENT_STAGE: '#38bdf8',
  E_ADMIN_SAFETY: '#10b981',
};

export function formatKw(value: number): string {
  return `${value.toFixed(1)} kW`;
}

export function formatKwh(value: number): string {
  return `${value.toFixed(1)} kWh`;
}

export function formatPct(fraction: number): string {
  return `${(fraction * 100).toFixed(1)}%`;
}

export function deriveStepAlerts(
  config: FestivalConfig,
  step: BusStepState,
  lpNotes: BindingConstraintNote[] = [],
): OperationalAlert[] {
  const alerts: OperationalAlert[] = [];

  if (step.critical_unserved_kw > 1e-4) {
    alerts.push({
      id: 'crit-unserved',
      severity: 'critical',
      title: 'Critical Load Shortage',
      message: 'Safety, comms, or cold-chain demand exceeds physically available supply at this interval.',
      metric: formatKw(step.critical_unserved_kw),
    });
  }

  if (step.essential_unserved_kw > 1e-4) {
    alerts.push({
      id: 'ess-unserved',
      severity: 'critical',
      title: 'Essential Load Unserved',
      message: 'Heating or essential cooking load cannot be fully supplied at this interval.',
      metric: formatKw(step.essential_unserved_kw),
    });
  }

  if (step.bus_overload_kw > 1e-4) {
    alerts.push({
      id: 'bus-overload',
      severity: 'critical',
      title: 'Distribution Bus Thermal Limit Exceeded',
      message: `Bus throughput exceeded ${config.bus.max_throughput_kw} kW rating.`,
      metric: formatKw(step.bus_throughput_kw),
    });
  }

  if (step.generator_available_kw <= 1e-4) {
    alerts.push({
      id: 'gen-offline-fault',
      severity: 'critical',
      title: 'Primary Generator Unavailable',
      message: 'Zero generator capacity available; microgrid relying on solar PV and battery storage.',
      metric: '0.0 kW',
    });
  } else if (step.generator_output_kw / step.generator_available_kw >= 0.85) {
    alerts.push({
      id: 'gen-high-load',
      severity: 'warning',
      title: 'High Generator Loading',
      message: 'Primary generator is operating near its available capacity limit with thin reserve margin.',
      metric: formatPct(step.generator_output_kw / step.generator_available_kw),
    });
  }

  if (step.flexible_curtailment_kw > 1e-4) {
    alerts.push({
      id: 'flex-curt',
      severity: 'warning',
      title: 'Flexible Load Curtailed',
      message: 'Discretionary or flexible loads curtailed to protect higher-priority zones.',
      metric: formatKw(step.flexible_curtailment_kw),
    });
  }

  const socMargin = step.battery_soc_end_fraction - config.battery.soc_min_fraction;
  if (socMargin <= 0.05) {
    alerts.push({
      id: 'bat-soc-floor',
      severity: 'warning',
      title: 'Battery Reserve Near Minimum SOC',
      message: `BESS is within 5% of its ${formatPct(config.battery.soc_min_fraction)} minimum SOC floor.`,
      metric: formatPct(step.battery_soc_end_fraction),
    });
  }

  if (step.ambient_temp_c <= -5.0) {
    alerts.push({
      id: 'cold-weather',
      severity: 'warning',
      title: 'Extreme Cold Heating Surge',
      message: 'Sub-zero ambient temperature is driving elevated electric space-heating load.',
      metric: `${step.ambient_temp_c.toFixed(1)} °C`,
    });
  }

  if (Math.abs(step.balance_residual_kw) <= 1e-6 && alerts.length === 0) {
    alerts.push({
      id: 'healthy',
      severity: 'info',
      title: 'Microgrid Balanced & Nominal',
      message: `Power balance verified (residual ${step.balance_residual_kw.toExponential(1)} kW). All 5 zones supplied.`,
      metric: step.hour_label,
    });
  }

  // Append top optimiser binding explanation when available
  lpNotes.slice(0, 2).forEach((note, idx) => {
    alerts.push({
      id: `lp-note-${idx}`,
      severity: note.category === 'CRITICAL_SHORTFALL' ? 'critical' : 'info',
      title: `LP Insight: ${note.category.replace(/_/g, ' ')}`,
      message: note.explanation,
      metric: `${note.peak_or_total_value.toFixed(1)} ${note.unit}`,
    });
  });

  return alerts;
}
