import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Award, LayoutDashboard, RefreshCw, ShieldAlert, Snowflake } from 'lucide-react';
import {
  fetchDefaultFestival,
  fetchResiliencePassport,
  fetchScenarioPresets,
  runBaselineSimulation,
  runOptimisation,
  runScenario,
} from './api/frostgridApi';
import { AssetMonitorCards } from './components/AssetMonitorCards';
import { CrisisRecoveryLab } from './components/CrisisRecoveryLab';
import { EnergyCharts } from './components/EnergyCharts';
import { EnergyFlowDiagram } from './components/EnergyFlowDiagram';
import { FestivalMap } from './components/FestivalMap';
import { InspectorPanel } from './components/InspectorPanel';
import { OverviewBar } from './components/OverviewBar';
import { PlaybackBar } from './components/PlaybackBar';
import { ResiliencePassportView } from './components/ResiliencePassportView';
import type {
  BindingConstraintNote,
  DispatchMode,
  FestivalConfig,
  ResiliencePassport,
  ScenarioRunResult,
  ScenarioSpec,
  SelectedEntity,
  SimulationResult,
} from './types/frostgrid';

type ActiveTab = 'TWIN' | 'SCENARIOS' | 'PASSPORT';

export function App() {
  const [config, setConfig] = useState<FestivalConfig | null>(null);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [lpNotes, setLpNotes] = useState<BindingConstraintNote[]>([]);
  const [dispatchMode, setDispatchMode] = useState<DispatchMode>('RULE_BASED');
  const [activeStateLabel, setActiveStateLabel] = useState<'BASELINE' | 'DISRUPTED' | 'RECOVERED'>('BASELINE');

  const [presets, setPresets] = useState<ScenarioSpec[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState<string>('GENERATOR_FAILURE');
  const [scenarioResult, setScenarioResult] = useState<ScenarioRunResult | null>(null);
  const [runningScenario, setRunningScenario] = useState<boolean>(false);

  const [passport, setPassport] = useState<ResiliencePassport | null>(null);
  const [loadingPassport, setLoadingPassport] = useState<boolean>(false);

  const [activeTab, setActiveTab] = useState<ActiveTab>('TWIN');
  const [loading, setLoading] = useState<boolean>(true);
  const [loadingMode, setLoadingMode] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [stepIndex, setStepIndex] = useState<number>(72);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [speedMultiplier, setSpeedMultiplier] = useState<number>(1);
  const [selected, setSelected] = useState<SelectedEntity>({
    kind: 'ZONE',
    zoneId: 'A_HEATED_TENTS',
  });

  const loadInitialData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cfg, sim, presetList] = await Promise.all([
        fetchDefaultFestival(),
        runBaselineSimulation('RULE_BASED'),
        fetchScenarioPresets(),
      ]);
      setConfig(cfg);
      setSimulation(sim);
      setPresets(presetList);
      if (presetList.some((p) => p.scenario_id === 'GENERATOR_FAILURE')) {
        setSelectedPresetId('GENERATOR_FAILURE');
      } else if (presetList.length > 0) {
        setSelectedPresetId(presetList[0].scenario_id);
      }
      setLpNotes([]);
      setDispatchMode('RULE_BASED');
      setActiveStateLabel('BASELINE');
      setStepIndex(sim.kpis.peak_demand_step);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to reach FrostGrid backend API.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    if (!isPlaying || !simulation) return;
    const intervalMs = Math.round(900 / speedMultiplier);
    const timer = window.setInterval(() => {
      setStepIndex((prev) => {
        if (prev >= simulation.steps.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, simulation, speedMultiplier]);

  const handleDispatchModeChange = async (mode: DispatchMode) => {
    if (mode === dispatchMode || !config) return;
    setLoadingMode(true);
    setError(null);
    try {
      if (mode === 'OPTIMISED_LP') {
        const opt = await runOptimisation({ includeBaselineComparison: true });
        if (!opt.simulation_result || !opt.constraints_verified) {
          setError(`Optimisation did not produce a verified feasible dispatch: ${opt.solver_message}`);
          return;
        }
        setSimulation(opt.simulation_result);
        setLpNotes(opt.explanations);
        setDispatchMode('OPTIMISED_LP');
        setActiveStateLabel('BASELINE');
      } else {
        const sim = await runBaselineSimulation('RULE_BASED');
        setSimulation(sim);
        setLpNotes([]);
        setDispatchMode('RULE_BASED');
        setActiveStateLabel('BASELINE');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch dispatch mode.');
    } finally {
      setLoadingMode(false);
    }
  };

  const handleRunScenario = async (spec: ScenarioSpec) => {
    setRunningScenario(true);
    setError(null);
    try {
      const result = await runScenario(spec);
      setScenarioResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Scenario execution failed.');
    } finally {
      setRunningScenario(false);
    }
  };

  const handleGeneratePassport = async () => {
    setLoadingPassport(true);
    setError(null);
    try {
      const result = await fetchResiliencePassport();
      setPassport(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate Resilience Passport.');
    } finally {
      setLoadingPassport(false);
    }
  };

  const handleInspectStateOnTwin = (state: 'BASELINE' | 'DISRUPTED' | 'RECOVERED') => {
    if (!scenarioResult) return;
    if (state === 'BASELINE') {
      setSimulation(scenarioResult.baseline_simulation);
      setLpNotes([]);
      setDispatchMode('RULE_BASED');
    } else if (state === 'DISRUPTED') {
      setSimulation(scenarioResult.disrupted_simulation);
      setLpNotes([]);
      setDispatchMode('RULE_BASED');
    } else {
      setSimulation(scenarioResult.recovered_simulation);
      setLpNotes(scenarioResult.lp_explanations);
      setDispatchMode('OPTIMISED_LP');
    }
    setActiveStateLabel(state);
    setIsPlaying(false);
    setActiveTab('TWIN');
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-frost-950 p-6">
        <div className="flex flex-col items-center gap-3 text-slate-300">
          <Snowflake className="h-8 w-8 animate-spin text-sky-400" />
          <p className="text-sm font-medium">Loading FrostGrid simulation data from backend API...</p>
        </div>
      </div>
    );
  }

  if (error && (!config || !simulation)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-frost-950 p-6">
        <div className="max-w-md rounded-xl border border-rose-500/40 bg-frost-900 p-6 text-center">
          <AlertTriangle className="mx-auto h-8 w-8 text-rose-400" />
          <h1 className="mt-3 text-lg font-semibold text-slate-50">Backend API Unavailable</h1>
          <p className="mt-2 text-sm text-slate-400">{error}</p>
          <p className="mt-3 rounded-lg bg-frost-950 p-2.5 font-mono text-[11px] text-slate-300">
            backend\.venv\Scripts\uvicorn.exe frostgrid.main:app --port 8000
          </p>
          <p className="mt-2 text-[11px] text-slate-500">
            FrostGrid never substitutes fabricated live telemetry when backend simulation data is unavailable.
          </p>
          <button
            type="button"
            onClick={() => void loadInitialData()}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-frost-950 hover:bg-sky-400"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Retry Connection
          </button>
        </div>
      </div>
    );
  }

  if (!config || !simulation) return null;

  const activeStep = simulation.steps[Math.min(stepIndex, simulation.steps.length - 1)];

  return (
    <div className="min-h-screen bg-frost-950 text-slate-100">
      <div className="mx-auto max-w-[1600px] space-y-4 p-4 lg:p-5">
        {error && (
          <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{error}</span>
          </div>
        )}

        <OverviewBar
          config={config}
          simulation={simulation}
          activeStep={activeStep}
          dispatchMode={dispatchMode}
          loadingMode={loadingMode}
          onDispatchModeChange={(mode) => void handleDispatchModeChange(mode)}
        />

        {/* Workspace Navigation Tabs */}
        <nav className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-frost-700/70 bg-frost-900/70 px-3 py-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab('TWIN')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                activeTab === 'TWIN'
                  ? 'bg-sky-500/20 text-sky-200 ring-1 ring-sky-400/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <LayoutDashboard className="h-3.5 w-3.5" /> Digital Twin Control Centre
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('SCENARIOS')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                activeTab === 'SCENARIOS'
                  ? 'bg-amber-500/20 text-amber-200 ring-1 ring-amber-400/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" /> Crisis &amp; Recovery Lab
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('PASSPORT')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                activeTab === 'PASSPORT'
                  ? 'bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/40'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Award className="h-3.5 w-3.5" /> Resilience Passport
            </button>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-slate-400">
            <span>Active Twin State:</span>
            <span
              className={`rounded px-2 py-0.5 font-semibold uppercase ${
                activeStateLabel === 'DISRUPTED'
                  ? 'bg-rose-500/20 text-rose-300'
                  : activeStateLabel === 'RECOVERED'
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'bg-sky-500/20 text-sky-300'
              }`}
            >
              {activeStateLabel}
            </span>
            {scenarioResult && activeStateLabel !== 'BASELINE' && (
              <span className="font-mono text-[10px] text-slate-400">
                ({scenarioResult.scenario.scenario_id})
              </span>
            )}
          </div>
        </nav>

        {activeTab === 'PASSPORT' ? (
          <ResiliencePassportView
            passport={passport}
            loading={loadingPassport}
            onGenerate={() => void handleGeneratePassport()}
          />
        ) : activeTab === 'SCENARIOS' ? (
          <CrisisRecoveryLab
            presets={presets}
            selectedPresetId={selectedPresetId}
            scenarioResult={scenarioResult}
            running={runningScenario}
            onSelectPreset={(spec) => setSelectedPresetId(spec.scenario_id)}
            onRunScenario={(spec) => void handleRunScenario(spec)}
            onInspectStateOnTwin={handleInspectStateOnTwin}
          />
        ) : (
          <>
            <PlaybackBar
              steps={simulation.steps}
              currentStepIndex={stepIndex}
              isPlaying={isPlaying}
              speedMultiplier={speedMultiplier}
              onTogglePlay={() => {
                if (!isPlaying && stepIndex >= simulation.steps.length - 1) {
                  setStepIndex(0);
                }
                setIsPlaying((p) => !p);
              }}
              onRestart={() => {
                setIsPlaying(false);
                setStepIndex(0);
              }}
              onStepChange={(idx) => {
                setIsPlaying(false);
                setStepIndex(idx);
              }}
              onSpeedChange={setSpeedMultiplier}
            />

            <section className="grid gap-4 xl:grid-cols-12">
              <div className="space-y-4 xl:col-span-9">
                <div className="grid gap-4 lg:grid-cols-2">
                  <FestivalMap
                    config={config}
                    activeStep={activeStep}
                    selected={selected}
                    onSelect={setSelected}
                  />
                  <EnergyFlowDiagram
                    config={config}
                    activeStep={activeStep}
                    selected={selected}
                    onSelect={setSelected}
                  />
                </div>

                <AssetMonitorCards
                  config={config}
                  simulation={simulation}
                  activeStep={activeStep}
                  onSelect={setSelected}
                />
              </div>

              <div className="xl:col-span-3">
                <InspectorPanel
                  config={config}
                  activeStep={activeStep}
                  selected={selected}
                  onSelect={setSelected}
                />
              </div>
            </section>

            <EnergyCharts
              config={config}
              simulation={simulation}
              activeStep={activeStep}
              lpNotes={lpNotes}
            />
          </>
        )}

        <footer className="rounded-lg border border-frost-800 bg-frost-900/50 px-4 py-2.5 text-center text-[11px] text-slate-400">
          {simulation.provenance.disclaimer} · Provenance:{' '}
          <span className="font-mono text-slate-300">{simulation.provenance.classification}</span> ·
          Config hash:{' '}
          <span className="font-mono text-slate-300">
            {simulation.provenance.input_hash?.slice(0, 12) ?? 'n/a'}
          </span>
        </footer>
      </div>
    </div>
  );
}
