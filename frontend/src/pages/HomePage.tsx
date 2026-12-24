import { HealthPanel } from '../components/HealthPanel';
import { ModeToggle } from '../components/ModeToggle';
import type { AppMode } from '../types/api';

interface HomePageProps {
  mode: AppMode;
  onModeChange: (mode: AppMode) => void;
}

export function HomePage({ mode, onModeChange }: HomePageProps) {
  return (
    <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
            Milestone 1 · Skeleton &amp; Health Check
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-white">
            PROOF OF REALITY
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-300">
            {mode === 'public'
              ? 'Local-first digital evidence helper designed to explain findings clearly without claiming a file is fake from one clue.'
              : 'Local-first forensic investigation workspace. Structured findings, tamper-evident audit logging, and resource-bounded local analyzers.'}
          </p>
        </div>
        <ModeToggle mode={mode} onChange={onModeChange} />
      </header>

      <section className="mt-8 grid gap-4 md:grid-cols-3">
        <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h2 className="text-sm font-semibold text-sky-300">1. Integrity</h2>
          <p className="mt-2 text-sm text-slate-300">
            {mode === 'public'
              ? 'Has this exact file changed since it was added here? Checked with a SHA-256 fingerprint.'
              : 'Byte-for-byte SHA-256 verification recalculated on access. Audit log is tamper-evident, not tamper-proof.'}
          </p>
        </article>
        <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h2 className="text-sm font-semibold text-emerald-300">
            2. Authenticity
          </h2>
          <p className="mt-2 text-sm text-slate-300">
            {mode === 'public'
              ? 'Are there technical clues worth reviewing? Missing metadata alone never proves a file is fake.'
              : 'Probabilistic technical indicators with required benign explanations and documented limitations.'}
          </p>
        </article>
        <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h2 className="text-sm font-semibold text-amber-300">
            3. Truthfulness
          </h2>
          <p className="mt-2 text-sm text-slate-300">
            {mode === 'public'
              ? 'Is the real-world story about the file true? File checks alone cannot prove that.'
              : 'Outside automated file forensics; requires external corroboration and human judgment.'}
          </p>
        </article>
      </section>

      <div className="mt-8">
        <HealthPanel mode={mode} />
      </div>

      <section className="mt-8 rounded-xl border border-slate-800 bg-slate-900/40 p-5 text-sm text-slate-400">
        <p className="font-medium text-slate-200">Current Scope</p>
        <p className="mt-1">
          Only the project skeleton and local health check are implemented in
          Milestone 1. Evidence upload, forensic analysis (Reality Check), Truth
          Trail, Forensic Copilot, and Trust Report PDFs are intentionally left
          for upcoming milestones.
        </p>
      </section>
    </main>
  );
}
