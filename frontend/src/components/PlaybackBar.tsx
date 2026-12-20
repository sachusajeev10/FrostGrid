import {
  ChevronLeft,
  ChevronRight,
  Pause,
  Play,
  RotateCcw,
  Sun,
  ThermometerSnowflake,
  Users,
} from 'lucide-react';
import type { BusStepState } from '../types/frostgrid';
import { formatPct } from '../utils/alerts';

interface PlaybackBarProps {
  steps: BusStepState[];
  currentStepIndex: number;
  isPlaying: boolean;
  speedMultiplier: number;
  onTogglePlay: () => void;
  onRestart: () => void;
  onStepChange: (index: number) => void;
  onSpeedChange: (speed: number) => void;
}

export function PlaybackBar({
  steps,
  currentStepIndex,
  isPlaying,
  speedMultiplier,
  onTogglePlay,
  onRestart,
  onStepChange,
  onSpeedChange,
}: PlaybackBarProps) {
  const step = steps[currentStepIndex];

  return (
    <section className="rounded-xl border border-frost-700/80 bg-frost-900/90 p-3.5 shadow-md">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        {/* Controls */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onTogglePlay}
            aria-label={isPlaying ? 'Pause simulation playback' : 'Play simulation playback'}
            className="flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-frost-950 transition hover:bg-sky-400"
          >
            {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {isPlaying ? 'Pause' : 'Play'}
          </button>
          <button
            type="button"
            onClick={onRestart}
            title="Restart at 00:00"
            aria-label="Restart simulation playback"
            className="rounded-lg border border-frost-700 bg-frost-850 p-2 text-slate-300 transition hover:border-frost-600 hover:text-white"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={currentStepIndex === 0}
            onClick={() => onStepChange(Math.max(0, currentStepIndex - 1))}
            aria-label="Previous 15-minute step"
            className="rounded-lg border border-frost-700 bg-frost-850 p-2 text-slate-300 transition hover:border-frost-600 disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={currentStepIndex >= steps.length - 1}
            onClick={() => onStepChange(Math.min(steps.length - 1, currentStepIndex + 1))}
            aria-label="Next 15-minute step"
            className="rounded-lg border border-frost-700 bg-frost-850 p-2 text-slate-300 transition hover:border-frost-600 disabled:opacity-40"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>

          <div className="ml-1 flex items-center rounded-lg border border-frost-700 bg-frost-950 p-0.5 text-[11px]">
            {[1, 2, 4].map((spd) => (
              <button
                key={spd}
                type="button"
                onClick={() => onSpeedChange(spd)}
                className={`rounded px-2 py-1 font-medium transition ${
                  speedMultiplier === spd
                    ? 'bg-frost-700 text-sky-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {spd}x
              </button>
            ))}
          </div>
        </div>

        {/* Timeline Scrubber */}
        <div className="flex flex-1 flex-col gap-1 lg:mx-4">
          <div className="flex items-center justify-between text-xs">
            <span className="font-mono font-semibold text-sky-300 tabular-nums">
              {step.hour_label} <span className="font-sans font-normal text-slate-400">(step {step.step + 1} / {steps.length})</span>
            </span>
            <span className="text-[11px] text-slate-400">15-minute intervals · 24h horizon</span>
          </div>
          <input
            type="range"
            min={0}
            max={steps.length - 1}
            value={currentStepIndex}
            onChange={(e) => onStepChange(Number(e.target.value))}
            aria-label="Simulation timeline scrubber"
            className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-frost-800 accent-sky-400"
          />
        </div>

        {/* Ambient context readouts */}
        <div className="flex flex-wrap items-center gap-4 text-xs text-slate-300 tabular-nums">
          <span className="flex items-center gap-1.5">
            <ThermometerSnowflake className="h-3.5 w-3.5 text-sky-300" />
            {step.ambient_temp_c.toFixed(1)} °C
          </span>
          <span className="flex items-center gap-1.5">
            <Sun className="h-3.5 w-3.5 text-amber-300" />
            {step.effective_irradiance_wm2.toFixed(0)} W/m²
          </span>
          <span className="flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5 text-emerald-300" />
            {formatPct(step.occupancy_fraction)} crowd
          </span>
        </div>
      </div>
    </section>
  );
}
