import type { AppMode } from '../types/api';

interface ModeToggleProps {
  mode: AppMode;
  onChange: (mode: AppMode) => void;
}

export function ModeToggle({ mode, onChange }: ModeToggleProps) {
  return (
    <div
      className="inline-flex rounded-lg border border-slate-700 bg-slate-900 p-1"
      role="group"
      aria-label="Workspace mode"
    >
      <button
        type="button"
        onClick={() => onChange('public')}
        className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
          mode === 'public'
            ? 'bg-sky-500 text-slate-950'
            : 'text-slate-300 hover:text-white'
        }`}
      >
        Public Mode
      </button>
      <button
        type="button"
        onClick={() => onChange('professional')}
        className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
          mode === 'professional'
            ? 'bg-emerald-500 text-slate-950'
            : 'text-slate-300 hover:text-white'
        }`}
      >
        Professional Mode
      </button>
    </div>
  );
}
