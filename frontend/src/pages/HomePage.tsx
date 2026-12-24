import { useCallback, useEffect, useState } from 'react';
import {
  fetchCustodyHistory,
  fetchEvidenceDetail,
  fetchEvidenceList,
} from '../api/client';
import { EvidenceDetailPanel } from '../components/EvidenceDetailPanel';
import { EvidenceUploader } from '../components/EvidenceUploader';
import { HealthPanel } from '../components/HealthPanel';
import { ModeToggle } from '../components/ModeToggle';
import type {
  AppMode,
  CustodyHistoryResponse,
  EvidenceDetailResponse,
  EvidenceIngestResponse,
  EvidenceSummary,
} from '../types/api';

interface HomePageProps {
  mode: AppMode;
  onModeChange: (mode: AppMode) => void;
}

export function HomePage({ mode, onModeChange }: HomePageProps) {
  const [evidenceList, setEvidenceList] = useState<EvidenceSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] =
    useState<EvidenceDetailResponse | null>(null);
  const [selectedHistory, setSelectedHistory] =
    useState<CustodyHistoryResponse | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const loadList = useCallback(async () => {
    setListError(null);
    try {
      const data = await fetchEvidenceList(50, 0);
      setEvidenceList(data.items);
      return data.items;
    } catch (err) {
      setListError(
        err instanceof Error ? err.message : 'Could not load evidence list.'
      );
      return [];
    }
  }, []);

  const loadEvidenceDetails = useCallback(async (evidenceId: string) => {
    setLoadingDetail(true);
    try {
      const [detail, history] = await Promise.all([
        fetchEvidenceDetail(evidenceId),
        fetchCustodyHistory(evidenceId),
      ]);
      setSelectedDetail(detail);
      setSelectedHistory(history);
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      const items = await loadList();
      if (items.length > 0 && !selectedId) {
        setSelectedId(items[0].id);
        await loadEvidenceDetails(items[0].id);
      }
    })();
    // Only run initial hydration once on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUploaded = async (registered: EvidenceIngestResponse) => {
    await loadList();
    setSelectedId(registered.id);
    await loadEvidenceDetails(registered.id);
  };

  const handleSelect = async (evidenceId: string) => {
    setSelectedId(evidenceId);
    await loadEvidenceDetails(evidenceId);
  };

  const handleRefreshSelected = async (evidenceId: string) => {
    await loadList();
    await loadEvidenceDetails(evidenceId);
  };

  return (
    <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">
            Milestone 2 · Evidence DNA
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-white">
            PROOF OF REALITY
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-300">
            {mode === 'public'
              ? 'Public Verification Dashboard — upload an image or PDF to create a SHA-256 fingerprint and verify its file integrity later.'
              : 'Professional Investigation Dashboard — register evidence securely, inspect custody history, and recalculate SHA-256 integrity hashes.'}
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
              : 'Byte-for-byte SHA-256 verification recalculated on demand. Audit log is tamper-evident, not tamper-proof.'}
          </p>
        </article>
        <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <h2 className="text-sm font-semibold text-emerald-300">
            2. Authenticity
          </h2>
          <p className="mt-2 text-sm text-slate-300">
            {mode === 'public'
              ? 'SHA-256 alone cannot tell if a photo or PDF was edited before upload. Analysis comes next.'
              : 'Not analyzed in Milestone 2. Reality Check forensic analyzers arrive in Milestones 3–4.'}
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
        <EvidenceUploader
          mode={mode}
          onUploaded={(reg) => void handleUploaded(reg)}
        />
      </div>

      {/* Selected Evidence Detail */}
      {loadingDetail && !selectedDetail && (
        <p className="mt-6 text-sm text-slate-400">Loading evidence record…</p>
      )}
      {selectedDetail && (
        <div className="mt-8">
          <EvidenceDetailPanel
            mode={mode}
            detail={selectedDetail}
            history={selectedHistory}
            onRefresh={handleRefreshSelected}
          />
        </div>
      )}

      {/* Registered Evidence List */}
      <section className="mt-8 rounded-xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-white">
            Registered Evidence ({evidenceList.length})
          </h2>
          <button
            type="button"
            onClick={() => void loadList()}
            className="rounded-md border border-slate-700 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800"
          >
            Refresh List
          </button>
        </div>

        {listError && (
          <p className="mt-3 text-xs text-amber-300">{listError}</p>
        )}

        {evidenceList.length === 0 ? (
          <p className="mt-3 text-sm text-slate-400">
            No evidence registered yet. Upload an image or PDF above to create
            your first Evidence DNA record.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-slate-800">
            {evidenceList.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => void handleSelect(item.id)}
                  className={`flex w-full flex-wrap items-center justify-between gap-3 px-2 py-3 text-left transition hover:bg-slate-800/40 ${
                    selectedId === item.id ? 'bg-slate-800/50' : ''
                  }`}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-100">
                      {item.original_filename}
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                      ID: {item.id.slice(0, 8)}… · SHA-256:{' '}
                      {item.sha256.slice(0, 12)}…
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-300">
                      {item.evidence_type}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-medium ${
                        item.integrity_status === 'mismatch_detected'
                          ? 'bg-rose-500/20 text-rose-300'
                          : item.integrity_status === 'verified_match'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-sky-500/20 text-sky-300'
                      }`}
                    >
                      {item.integrity_status.replace(/_/g, ' ')}
                    </span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="mt-8">
        <HealthPanel mode={mode} />
      </div>

      <section className="mt-8 rounded-xl border border-slate-800 bg-slate-900/40 p-5 text-sm text-slate-400">
        <p className="font-medium text-slate-200">Current Scope</p>
        <p className="mt-1">
          Milestone 2 implements Evidence DNA (secure upload, signature &amp;
          content validation, SHA-256 fingerprinting, integrity re-verification,
          and tamper-evident custody history). Image/PDF forensic analysis,
          Truth Trail, Forensic Copilot, and PDF Trust Reports are intentionally
          deferred to upcoming milestones.
        </p>
      </section>
    </main>
  );
}
