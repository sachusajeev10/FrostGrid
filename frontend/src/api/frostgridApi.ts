/**
 * Dedicated API communication layer for FrostGrid backend (/api/v1).
 * Kept completely separate from React presentation components.
 */

import type {
  DispatchMode,
  FestivalConfig,
  OptimisationResult,
  ResiliencePassport,
  ScenarioRunResult,
  ScenarioSpec,
  SimulationResult,
} from '../types/frostgrid';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '/api/v1';

export class FrostGridApiError extends Error {
  status: number;
  errorCode: string;

  constructor(message: string, status: number, errorCode = 'API_ERROR') {
    super(message);
    this.name = 'FrostGridApiError';
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let errorCode = 'HTTP_ERROR';
    try {
      const body = (await response.json()) as { message?: string; error_code?: string; detail?: string };
      message = body.message ?? body.detail ?? message;
      errorCode = body.error_code ?? errorCode;
    } catch {
      // Keep generic message if response body is not JSON.
    }
    throw new FrostGridApiError(message, response.status, errorCode);
  }

  return (await response.json()) as T;
}

export async function fetchDefaultFestival(signal?: AbortSignal): Promise<FestivalConfig> {
  return requestJson<FestivalConfig>('/festival/default', { signal });
}

export async function runBaselineSimulation(
  dispatchMode: DispatchMode = 'RULE_BASED',
  signal?: AbortSignal,
): Promise<SimulationResult> {
  return requestJson<SimulationResult>('/simulations/baseline', {
    method: 'POST',
    body: JSON.stringify({ dispatch_mode: dispatchMode }),
    signal,
  });
}

export async function runOptimisation(
  options: {
    strictCriticalProtection?: boolean;
    terminalSocTargetFraction?: number | null;
    includeBaselineComparison?: boolean;
  } = {},
  signal?: AbortSignal,
): Promise<OptimisationResult> {
  return requestJson<OptimisationResult>('/optimise', {
    method: 'POST',
    body: JSON.stringify({
      strict_critical_protection: options.strictCriticalProtection ?? false,
      terminal_soc_target_fraction: options.terminalSocTargetFraction ?? null,
      include_baseline_comparison: options.includeBaselineComparison ?? true,
    }),
    signal,
  });
}

export async function fetchScenarioPresets(signal?: AbortSignal): Promise<ScenarioSpec[]> {
  return requestJson<ScenarioSpec[]>('/scenarios/presets', { signal });
}

export async function runScenario(
  spec: ScenarioSpec,
  signal?: AbortSignal,
): Promise<ScenarioRunResult> {
  return requestJson<ScenarioRunResult>('/scenarios/run', {
    method: 'POST',
    body: JSON.stringify(spec),
    signal,
  });
}

export async function fetchResiliencePassport(
  signal?: AbortSignal,
): Promise<ResiliencePassport> {
  return requestJson<ResiliencePassport>('/resilience/passport', { signal });
}
