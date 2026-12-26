import type { AppMode } from '../types/api';

interface ModeToggleProps {
  mode: AppMode;
  onChange: (mode: AppMode) => void;
}

export function ModeToggle({ mode, onChange }: ModeToggleProps) {
  return (
    <div className="flex flex-col items-end gap-1">
      <div
        className="inline-flex rounded-xl border border-slate-700 bg-slate-900 p-1"
        role="group"
        aria-label="Dashboard view"
      >
        <button
          type="button"
          onClick={() => onChange('public')}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-semibold transition ${
            mode === 'public'
              ? 'bg-sky-500 text-slate-950 shadow-sm'
              : 'text-slate-300 hover:text-white'
          }`}
        >
          Simple View
        </button>
        <button
          type="button"
          onClick={() => onChange('professional')}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-semibold transition ${
            mode === 'professional'
              ? 'bg-emerald-500 text-slate-950 shadow-sm'
              : 'text-slate-300 hover:text-white'
          }`}
        >
          Advanced View
        </button>
      </div>
      <p className="text-[11px] text-slate-400">
        {mode === 'public'
          ? 'Plain-language summary (default)'
          : 'EXIF, SHA-256, pHash, ELA, findings & custody log'}
      </p>
    </div>
  );
}
