/**
 * TypeScript interfaces mirroring FrostGrid FastAPI Pydantic schemas.
 * All physical units are explicitly encoded in field suffixes (_kw, _kwh, _c, _wm2, _l, _fraction).
 */

export type ZoneId =
  | 'A_HEATED_TENTS'
  | 'B_FOOD_BEVERAGE'
  | 'C_DECORATIVE_LIGHTING'
  | 'D_ENTERTAINMENT_STAGE'
  | 'E_ADMIN_SAFETY';

export type LoadCriticality = 'CRITICAL' | 'ESSENTIAL' | 'FLEXIBLE' | 'DISCRETIONARY';

export type DispatchMode = 'RULE_BASED' | 'OPTIMISED_LP';

export type AssetType = 'GENERATOR' | 'SOLAR_PV' | 'BATTERY' | 'BUS' | 'LOAD';

export type DataProvenance =
  | 'SYNTHETIC_ASSUMPTION'
  | 'MODEL_CALCULATION'
  | 'SIMULATED_RESULT'
  | 'EXPERIMENTALLY_VALIDATED'
  | 'REAL_WORLD_OPERATIONAL';

export interface ProvenanceMeta {
  classification: DataProvenance;
  is_synthetic: boolean;
  source_note: string;
  schema_version: string;
  disclaimer: string;
  input_hash: string | null;
}

export interface Zone {
  zone_id: ZoneId;
  code: string;
  name: string;
  description: string;
  target_priority_note: string;
}

export interface ElectricalLoad {
  load_id: string;
  category: AssetType;
  name: string;
  zone_id: ZoneId;
  criticality: LoadCriticality;
  priority_rank: number;
  rated_peak_kw: number;
  base_load_kw: number;
  temp_sensitivity_kw_per_c: number;
  temp_reference_c: number;
  occupancy_sensitivity_fraction: number;
  operating_hours_label: string;
  active_schedule_fraction: number[];
  sheddable: boolean;
  min_restore_fraction: number;
  description: string;
}

export interface GeneratorAsset {
  asset_id: string;
  category: AssetType;
  name: string;
  rated_power_kw: number;
  min_stable_load_kw: number;
  fuel_rate_l_per_kwh: number;
  no_load_fuel_l_per_hr: number;
  startup_delay_steps: number;
  availability_mask: number[];
}

export interface SolarPVAsset {
  asset_id: string;
  category: AssetType;
  name: string;
  nameplate_kwp: number;
  inverter_max_kw: number;
  temp_derating_per_c: number;
  stc_temp_c: number;
  system_loss_factor: number;
  curtailment_allowed: boolean;
  availability_mask: number[];
}

export interface BatteryAsset {
  asset_id: string;
  category: AssetType;
  name: string;
  usable_capacity_kwh: number;
  max_charge_kw: number;
  max_discharge_kw: number;
  charge_efficiency: number;
  discharge_efficiency: number;
  soc_min_fraction: number;
  soc_max_fraction: number;
  soc_init_fraction: number;
}

export interface DistributionBus {
  asset_id: string;
  category: AssetType;
  name: string;
  max_throughput_kw: number;
  nominal_voltage_v: number;
}

export interface AssetRelationship {
  relationship_id: string;
  source_id: string;
  target_id: string;
  relationship_type: 'SUPPLIES' | 'BIDIRECTIONAL_STORAGE' | 'FEEDS_ZONE' | 'HOSTS_LOAD';
  description: string;
}

export interface FestivalConfig {
  festival_id: string;
  name: string;
  location_label: string;
  dt_hours: number;
  steps: number;
  zones: Zone[];
  loads: ElectricalLoad[];
  generator: GeneratorAsset;
  solar_pv: SolarPVAsset;
  battery: BatteryAsset;
  bus: DistributionBus;
  asset_relationships: AssetRelationship[];
  provenance: ProvenanceMeta;
}

export interface LoadStepAllocation {
  load_id: string;
  zone_id: ZoneId;
  criticality: LoadCriticality;
  demand_kw: number;
  served_kw: number;
  flexible_curtailed_kw: number;
  unserved_kw: number;
}

export interface BusStepState {
  step: number;
  hour_label: string;
  ambient_temp_c: number;
  effective_irradiance_wm2: number;
  occupancy_fraction: number;
  total_demand_kw: number;
  heating_demand_kw: number;
  scheduled_demand_kw: number;
  served_load_kw: number;
  flexible_curtailment_kw: number;
  essential_unserved_kw: number;
  critical_unserved_kw: number;
  total_unserved_kw: number;
  pv_available_kw: number;
  pv_used_kw: number;
  pv_curtailment_kw: number;
  generator_available_kw: number;
  generator_output_kw: number;
  generator_online: boolean;
  generator_below_min_stable?: boolean;
  generator_fuel_l: number;
  battery_charge_kw: number;
  battery_discharge_kw: number;
  battery_loss_kw: number;
  battery_soc_start_fraction: number;
  battery_soc_end_fraction: number;
  battery_energy_end_kwh: number;
  bus_throughput_kw: number;
  bus_overload_kw: number;
  balance_residual_kw: number;
  zone_demand_kw: Record<ZoneId, number>;
  zone_served_kw: Record<ZoneId, number>;
  zone_curtailed_kw: Record<ZoneId, number>;
  zone_unserved_kw: Record<ZoneId, number>;
  load_allocations: LoadStepAllocation[];
}

export interface ZoneSimulationSummary {
  zone_id: ZoneId;
  demand_kwh: number;
  served_kwh: number;
  flexible_curtailed_kwh: number;
  unserved_kwh: number;
  peak_demand_kw: number;
}

export interface LoadSimulationSummary {
  load_id: string;
  zone_id: ZoneId;
  criticality: LoadCriticality;
  demand_kwh: number;
  served_kwh: number;
  flexible_curtailed_kwh: number;
  unserved_kwh: number;
  peak_demand_kw: number;
}

export interface SimulationKPIs {
  total_demand_kwh: number;
  total_served_kwh: number;
  heating_demand_kwh: number;
  scheduled_demand_kwh: number;
  peak_demand_kw: number;
  peak_demand_step: number;
  flexible_curtailment_kwh: number;
  essential_unserved_kwh: number;
  critical_unserved_kwh: number;
  total_unserved_kwh: number;
  critical_service_fraction: number;
  overall_service_fraction: number;
  pv_available_kwh: number;
  pv_used_kwh: number;
  pv_curtailment_kwh: number;
  generator_energy_kwh: number;
  generator_fuel_total_l: number;
  generator_online_steps: number;
  generator_peak_utilization_fraction: number;
  battery_charged_kwh: number;
  battery_discharged_kwh: number;
  battery_loss_kwh: number;
  battery_soc_min_reached: number;
  battery_soc_max_reached: number;
  battery_soc_end_fraction: number;
  max_abs_balance_residual_kw: number;
  bus_overload_steps: number;
  shortage_steps: number;
  curtailment_steps: number;
}

export interface SimulationResult {
  festival_id: string;
  dispatch_mode: DispatchMode;
  dt_hours: number;
  steps: BusStepState[];
  zone_summaries: ZoneSimulationSummary[];
  load_summaries: LoadSimulationSummary[];
  kpis: SimulationKPIs;
  provenance: ProvenanceMeta;
}

export interface BindingConstraintNote {
  category: string;
  step_count: number;
  peak_or_total_value: number;
  unit: string;
  explanation: string;
}

export interface ConstraintAudit {
  all_passed: boolean;
  max_power_balance_residual_kw: number;
  max_battery_dynamics_residual_kwh: number;
  max_soc_violation_fraction: number;
  max_generator_limit_violation_kw: number;
  max_pv_limit_violation_kw: number;
  max_battery_power_violation_kw: number;
  max_bus_limit_violation_kw: number;
  max_simultaneous_ch_dis_product_kw2: number;
  simultaneous_ch_dis_steps: number;
  critical_load_unserved_kwh: number;
}

export interface StrategyMetrics {
  strategy_name: string;
  operating_cost_eur: number;
  total_objective_cost_eur: number;
  generator_energy_kwh: number;
  generator_fuel_l: number;
  battery_throughput_kwh: number;
  battery_soc_end_fraction: number;
  flexible_curtailment_kwh: number;
  essential_unserved_kwh: number;
  critical_unserved_kwh: number;
  total_unserved_kwh: number;
  critical_load_coverage_fraction: number;
}

export interface StrategyComparison {
  baseline: StrategyMetrics;
  optimised: StrategyMetrics;
  operating_cost_delta_eur: number;
  total_objective_cost_delta_eur: number;
  generator_energy_delta_kwh: number;
  battery_throughput_delta_kwh: number;
  unserved_energy_delta_kwh: number;
  critical_coverage_delta_fraction: number;
  flexible_curtailment_delta_kwh: number;
  summary_note: string;
}

export interface OptimisationResult {
  festival_id: string;
  status: 'OPTIMAL' | 'INFEASIBLE' | 'FAILED';
  constraints_verified: boolean;
  strict_critical_protection: boolean;
  terminal_soc_target_fraction: number | null;
  solver_name: string;
  solver_status_code: number;
  solver_message: string;
  objective_value: number | null;
  simulation_result: SimulationResult | null;
  audit: ConstraintAudit | null;
  explanations: BindingConstraintNote[];
  comparison: StrategyComparison | null;
  provenance: ProvenanceMeta;
}

export type SelectedEntity =
  | { kind: 'ASSET'; id: string }
  | { kind: 'ZONE'; zoneId: ZoneId }
  | { kind: 'LOAD'; loadId: string; zoneId: ZoneId };

export interface OperationalAlert {
  id: string;
  severity: 'critical' | 'warning' | 'info';
  title: string;
  message: string;
  metric?: string;
}

export type ScenarioPresetId =
  | 'COLD_WAVE'
  | 'HEATER_SURGE'
  | 'GENERATOR_FAILURE'
  | 'BATTERY_REDUCTION'
  | 'SOLAR_REDUCTION'
  | 'COMPOUND_CRISIS'
  | 'CUSTOM';

export interface DisruptionWindow {
  start_step: number;
  end_step: number;
}

export interface ScenarioSpec {
  scenario_id: ScenarioPresetId;
  name: string;
  description: string;
  cold_wave_delta_c: number;
  cold_wave_window: DisruptionWindow | null;
  heater_utilization_multiplier: number;
  heater_surge_window: DisruptionWindow | null;
  generator_availability_factor: number;
  generator_window: DisruptionWindow | null;
  battery_capacity_factor: number;
  battery_power_factor: number;
  solar_availability_factor: number;
  solar_cloud_cover_override: number | null;
  solar_window: DisruptionWindow | null;
  reserve_buffer_kw: number;
  terminal_soc_target_fraction: number | null;
}

export interface VulnerableZoneAssessment {
  zone_id: ZoneId;
  zone_code: string;
  zone_name: string;
  severity: 'CRITICAL' | 'HIGH' | 'MODERATE' | 'NOMINAL';
  demand_kwh: number;
  unserved_kwh: number;
  critical_unserved_kwh: number;
  flexible_curtailed_kwh: number;
  peak_shortfall_kw: number;
  affected_load_ids: string[];
  vulnerability_reason: string;
}

export interface RecoveryRequirements {
  additional_backup_power_kw: number;
  additional_storage_energy_kwh: number;
  critical_deficit_kwh: number;
  essential_deficit_kwh: number;
  estimated_recovery_duration_minutes: number;
  recommended_actions: string[];
}

export interface RestorationEvent {
  step: number;
  hour_label: string;
  load_id: string;
  load_name: string;
  zone_id: ZoneId;
  priority_rank: number;
  criticality: string;
  restored_kw: number;
  remaining_headroom_kw: number;
  rationale: string;
}

export interface RecoveryTimeline {
  recovery_start_step: number;
  recovery_start_label: string;
  full_restoration_step: number | null;
  full_restoration_label: string | null;
  reserve_buffer_kw: number;
  events: RestorationEvent[];
  restored_critical_count: number;
  total_curtailed_or_shed_loads: number;
  summary_note: string;
}

export interface StateComparisonRow {
  state_label: 'BASELINE' | 'DISRUPTED' | 'RECOVERED';
  dispatch_mode: string;
  total_demand_kwh: number;
  peak_demand_kw: number;
  generator_energy_kwh: number;
  generator_fuel_l: number;
  pv_used_kwh: number;
  battery_soc_min_fraction: number;
  battery_soc_end_fraction: number;
  flexible_curtailment_kwh: number;
  essential_unserved_kwh: number;
  critical_unserved_kwh: number;
  total_unserved_kwh: number;
  critical_coverage_fraction: number;
  operating_cost_eur: number;
  total_objective_cost_eur: number;
  max_abs_balance_residual_kw: number;
}

export interface ScenarioRunResult {
  scenario: ScenarioSpec;
  baseline_config_hash_before: string;
  baseline_config_hash_after: string;
  scenario_config_hash: string;
  baseline_isolated: boolean;
  baseline_simulation: SimulationResult;
  disrupted_simulation: SimulationResult;
  recovered_simulation: SimulationResult;
  recovered_status: 'OPTIMAL' | 'INFEASIBLE' | 'FAILED';
  recovered_constraints_verified: boolean;
  lp_explanations: BindingConstraintNote[];
  vulnerable_zones: VulnerableZoneAssessment[];
  recovery_requirements: RecoveryRequirements;
  recovery_timeline: RecoveryTimeline;
  state_comparison: [StateComparisonRow, StateComparisonRow, StateComparisonRow];
  provenance: ProvenanceMeta;
}

export type ResilienceGrade = 'A' | 'B' | 'C' | 'D' | 'F';

export interface DimensionScore {
  dimension_id: string;
  name: string;
  weight: number;
  score: number;
  weighted_contribution: number;
  source_scenarios: string;
  formula: string;
  inputs_summary: string;
  limitation: string;
  status: 'STRONG' | 'ADEQUATE' | 'WEAK' | 'CRITICAL';
}

export interface PassportRecommendation {
  priority: 'HIGH' | 'MEDIUM' | 'LOW';
  dimension_id: string;
  dimension_name: string;
  current_score: number;
  recommendation: string;
  expected_impact: string;
}

export interface ConfigurationAssessment {
  label: 'BASELINE' | 'IMPROVED';
  config_name: string;
  config_hash: string;
  generator_rated_kw: number;
  battery_capacity_kwh: number;
  battery_max_power_kw: number;
  battery_init_soc_fraction: number;
  solar_nameplate_kwp: number;
  overall_score: number;
  grade: ResilienceGrade;
  dimensions: DimensionScore[];
  recommendations: PassportRecommendation[];
  generator_failure_critical_cov_rb: number;
  generator_failure_critical_cov_lp: number;
  generator_failure_unserved_rb_kwh: number;
  compound_unserved_rb_kwh: number;
  compound_unserved_lp_kwh: number;
  cold_wave_flex_curt_kwh: number;
  battery_autonomy_hours: number;
}

export interface ResilienceUpgradeChange {
  parameter: string;
  baseline_value: string;
  improved_value: string;
  engineering_rationale: string;
}

export interface ResiliencePassport {
  passport_id: string;
  festival_id: string;
  festival_name: string;
  certification_notice: string;
  methodology_summary: string;
  baseline_config_isolated: boolean;
  baseline: ConfigurationAssessment;
  improved: ConfigurationAssessment;
  score_delta: number;
  upgrade_changes: ResilienceUpgradeChange[];
  dimension_deltas: Record<string, number>;
  executive_summary: string;
  provenance: ProvenanceMeta;
}
