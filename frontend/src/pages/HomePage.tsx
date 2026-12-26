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
import { PublicResultPanel } from '../components/PublicResultPanel';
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
        err instanceof Error ? err.message : 'Could not load saved files.'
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
    // Initial hydration only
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
    <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:py-10">
      {/* Unified Header with Simple / Advanced View Toggle */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
            PROOF OF REALITY
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-slate-300">
            Local-first image and document verification. Private on your device
            and honest about what file checks can show.
          </p>
        </div>
        <ModeToggle mode={mode} onChange={onModeChange} />
      </header>

      {/* Unified Dashboard Flow */}
      <div className="mt-8 space-y-6">
        {/* 1. Upload / Register File */}
        <EvidenceUploader
          mode={mode}
          onUploaded={(reg) => void handleUploaded(reg)}
        />

        {/* 2. Selected Evidence Results (Simple View or Advanced View on same data) */}
        {loadingDetail && !selectedDetail && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
            Loading selected file…
          </div>
        )}

        {selectedDetail &&
          (mode === 'public' ? (
            <PublicResultPanel
              detail={selectedDetail}
              onAnalysisCompleted={handleRefreshSelected}
            />
          ) : (
            <EvidenceDetailPanel
              detail={selectedDetail}
              history={selectedHistory}
              onRefresh={handleRefreshSelected}
            />
          ))}

        {/* 3. Unified Files List */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-white">
              {mode === 'public'
                ? `Your Checked Files (${evidenceList.length})`
                : `Registered Evidence (${evidenceList.length})`}
            </h2>
            <button
              type="button"
              onClick={() => void loadList()}
              className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800"
            >
              Refresh
            </button>
          </div>

          {listError && (
            <p className="mt-3 text-xs text-amber-300">{listError}</p>
          )}

          {evidenceList.length === 0 ? (
            <p className="mt-3 text-sm text-slate-400">
              No files uploaded yet. Choose an image or PDF above to get
              started.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-800">
              {evidenceList.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => void handleSelect(item.id)}
                    className={`flex w-full flex-wrap items-center justify-between gap-3 rounded-lg px-2.5 py-3 text-left transition hover:bg-slate-800/40 ${
                      selectedId === item.id ? 'bg-slate-800/60' : ''
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-100">
                        {item.original_filename}
                      </p>
                      {mode === 'professional' && (
                        <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                          ID: {item.id.slice(0, 8)}… · SHA-256:{' '}
                          {item.sha256.slice(0, 12)}…
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-slate-300">
                        {item.evidence_type}
                      </span>
                      {mode === 'professional' && (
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
                      )}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* 4. System Status (collapsed in Simple View, expanded in Advanced View) */}
        {mode === 'public' ? (
          <details className="rounded-2xl border border-slate-800/80 bg-slate-900/40 p-4">
            <summary className="cursor-pointer list-none text-xs font-medium text-slate-400 flex items-center justify-between">
              <span>Local app status (troubleshooting)</span>
              <span className="text-sky-400">Toggle</span>
            </summary>
            <div className="mt-4">
              <HealthPanel mode="public" />
            </div>
          </details>
        ) : (
          <HealthPanel mode="professional" />
        )}
      </div>
    </main>
  );
}
