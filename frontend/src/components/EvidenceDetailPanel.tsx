import { useState } from 'react';
import {
  addCustodyNote,
  getEvidenceDownloadUrl,
  verifyEvidenceIntegrity,
} from '../api/client';
import type {
  CustodyHistoryResponse,
  EvidenceDetailResponse,
  IntegrityStatus,
  IntegrityVerificationResponse,
} from '../types/api';
import { ImageAnalysisPanel } from './ImageAnalysisPanel';

interface EvidenceDetailPanelProps {
  detail: EvidenceDetailResponse;
  history: CustodyHistoryResponse | null;
  onRefresh: (evidenceId: string) => Promise<void>;
}

type ProTab = 'overview' | 'forensics' | 'custody';

function statusBadge(status: IntegrityStatus) {
  if (status === 'verified_match') {
    return {
      label: 'Integrity Verified (Matches Intake)',
      cls: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30',
    };
  }
  if (status === 'mismatch_detected') {
    return {
      label: 'Integrity Mismatch Detected',
      cls: 'bg-rose-500/20 text-rose-300 border-rose-500/30',
    };
  }
  return {
    label: 'Registered (Fingerprint Recorded)',
    cls: 'bg-sky-500/20 text-sky-300 border-sky-500/30',
  };
}

export function EvidenceDetailPanel({
  detail,
  history,
  onRefresh,
}: EvidenceDetailPanelProps) {
  const [activeTab, setActiveTab] = useState<ProTab>('overview');
  const [verifying, setVerifying] = useState(false);
  const [verifyResult, setVerifyResult] =
    useState<IntegrityVerificationResponse | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [noteText, setNoteText] = useState('');
  const [savingNote, setSavingNote] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);

  const badge = statusBadge(detail.integrity_status);

  const handleCopyHash = async () => {
    try {
      await navigator.clipboard.writeText(detail.sha256);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const handleVerify = async () => {
    setVerifying(true);
    setVerifyError(null);
    try {
      const result = await verifyEvidenceIntegrity(detail.id);
      setVerifyResult(result);
      await onRefresh(detail.id);
    } catch (err) {
      setVerifyError(
        err instanceof Error ? err.message : 'Integrity verification failed.'
      );
    } finally {
      setVerifying(false);
    }
  };

  const handleAddNote = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!noteText.trim()) return;
    setSavingNote(true);
    setNoteError(null);
    try {
      await addCustodyNote(detail.id, noteText.trim());
      setNoteText('');
      await onRefresh(detail.id);
    } catch (err) {
      setNoteError(
        err instanceof Error ? err.message : 'Could not save custody note.'
      );
    } finally {
      setSavingNote(false);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
      {/* Header & Primary Actions */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-5">
        <div className="min-w-0">
          <span
            className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.cls}`}
          >
            {badge.label}
          </span>
          <h2 className="mt-2 break-all text-xl font-semibold text-white">
            {detail.original_filename}
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Evidence ID:{' '}
            <code className="select-all text-slate-200">{detail.id}</code>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void handleVerify()}
            disabled={verifying}
            className="rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            {verifying ? 'Verifying...' : 'Verify Integrity'}
          </button>
          <a
            href={getEvidenceDownloadUrl(detail.id)}
            className="rounded-xl border border-slate-700 px-4 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-800"
          >
            Download Original
          </a>
        </div>
      </div>

      {/* Sub-navigation tabs */}
      <nav
        className="mt-4 flex flex-wrap gap-2 border-b border-slate-800 pb-4"
        aria-label="Evidence investigation sections"
      >
        <button
          type="button"
          onClick={() => setActiveTab('overview')}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
            activeTab === 'overview'
              ? 'bg-slate-800 text-white'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          Overview &amp; Evidence DNA
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('forensics')}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
            activeTab === 'forensics'
              ? 'bg-slate-800 text-white'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          Forensic Analysis
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('custody')}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
            activeTab === 'custody'
              ? 'bg-slate-800 text-white'
              : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
          }`}
        >
          Custody History ({history?.items.length ?? 0})
        </button>
      </nav>

      {/* Integrity Check Banner */}
      {verifyResult && (
        <div
          className={`mt-5 rounded-xl border p-3.5 text-sm ${
            verifyResult.matches
              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
              : 'border-rose-500/40 bg-rose-500/10 text-rose-200'
          }`}
        >
          <p className="font-medium">{verifyResult.message}</p>
          <p className="mt-1 text-xs opacity-90">
            Audit chain valid:{' '}
            <strong>
              {verifyResult.dna_chain_valid ? 'Yes' : 'No (tampering suspected)'}
            </strong>
          </p>
        </div>
      )}

      {verifyError && (
        <div className="mt-5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          {verifyError}
        </div>
      )}

      {/* TAB 1: Overview & Evidence DNA */}
      {activeTab === 'overview' && (
        <div className="mt-5 space-y-5">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                SHA-256 Fingerprint (Evidence DNA)
              </h3>
              <button
                type="button"
                onClick={() => void handleCopyHash()}
                className="rounded border border-slate-700 px-2.5 py-0.5 text-xs text-slate-300 hover:bg-slate-800"
              >
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <p className="mt-2 break-all font-mono text-xs text-sky-300 sm:text-sm">
              {detail.sha256}
            </p>
            <p className="mt-2 text-xs leading-relaxed text-slate-400">
              {detail.fingerprint_explanation}
            </p>
          </div>

          {detail.matching_evidence_ids.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-200">
              <strong>Exact byte duplicate found:</strong>{' '}
              {detail.matching_evidence_ids.length} other registered record(s)
              share this exact SHA-256 fingerprint.
            </div>
          )}

          <div>
            <h3 className="text-sm font-semibold text-slate-200">
              Registration Details
            </h3>
            <dl className="mt-2.5 grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">Original filename (sanitized)</dt>
                <dd className="mt-1 break-all font-medium text-slate-100">
                  {detail.original_filename}
                </dd>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">Declared ext / Detected MIME</dt>
                <dd className="mt-1 font-medium text-slate-100">
                  {detail.declared_extension} / {detail.detected_mime}
                </dd>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">File type / Exact size</dt>
                <dd className="mt-1 font-medium text-slate-100">
                  {detail.evidence_type} ·{' '}
                  {detail.file_size_bytes.toLocaleString()} bytes
                </dd>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">Uploaded (UTC)</dt>
                <dd className="mt-1 font-mono text-slate-200">
                  {detail.ingested_at}
                </dd>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">Last verified (UTC)</dt>
                <dd className="mt-1 font-mono text-slate-200">
                  {detail.last_verified_at || 'Not yet re-verified'}
                </dd>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5">
                <dt className="text-slate-400">Authenticity analysis</dt>
                <dd className="mt-1 font-medium capitalize text-slate-200">
                  {detail.authenticity_label.replace(/_/g, ' ')}
                </dd>
              </div>
            </dl>
            {detail.notes && (
              <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3.5 text-xs text-slate-300">
                <span className="font-semibold text-slate-400">
                  Intake notes:{' '}
                </span>
                {detail.notes}
              </div>
            )}
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3.5 text-xs">
              <p className="font-semibold text-sky-300">Integrity</p>
              <p className="mt-1.5 leading-relaxed text-slate-300">
                {detail.pillars.integrity.explanation}
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3.5 text-xs">
              <p className="font-semibold text-emerald-300">Authenticity</p>
              <p className="mt-1.5 leading-relaxed text-slate-300">
                {detail.pillars.authenticity_signals.explanation}
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3.5 text-xs">
              <p className="font-semibold text-amber-300">Truthfulness</p>
              <p className="mt-1.5 leading-relaxed text-slate-300">
                {detail.pillars.truthfulness.explanation}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Image Forensics */}
      {activeTab === 'forensics' && (
        <ImageAnalysisPanel
          evidenceId={detail.id}
          evidenceType={detail.evidence_type}
          mode="professional"
          onAnalysisCompleted={onRefresh}
        />
      )}

      {/* TAB 3: Custody History */}
      {activeTab === 'custody' && history && (
        <div className="mt-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">
              Custody History ({history.items.length})
            </h3>
            <span
              className={`rounded-md px-2.5 py-0.5 text-xs font-medium ${
                history.chain_valid
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-rose-500/20 text-rose-300'
              }`}
            >
              Hash chain: {history.chain_valid ? 'Valid' : 'Broken / Altered'}
            </span>
          </div>
          <p className="mt-1.5 text-xs text-slate-400">
            {history.limitation_note}
          </p>

          <ol className="mt-4 space-y-2.5">
            {history.items.map((ev) => (
              <li
                key={ev.id}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`rounded px-2 py-0.5 font-mono font-semibold ${
                      ev.event_type === 'INTEGRITY_MISMATCH'
                        ? 'bg-rose-500/20 text-rose-300'
                        : ev.event_type === 'INTEGRITY_VERIFIED'
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : 'bg-slate-800 text-slate-200'
                    }`}
                  >
                    {ev.event_type}
                  </span>
                  <span className="font-mono text-slate-400">
                    {ev.created_at}
                  </span>
                </div>
                <p className="mt-2 text-slate-200">{ev.summary}</p>
                <p className="mt-1.5 break-all font-mono text-[11px] text-slate-500">
                  event_hash: {ev.event_hash.slice(0, 16)}… · prev:{' '}
                  {ev.prev_event_hash
                    ? `${ev.prev_event_hash.slice(0, 16)}…`
                    : 'GENESIS'}
                </p>
              </li>
            ))}
          </ol>

          <form
            onSubmit={(e) => void handleAddNote(e)}
            className="mt-5 flex flex-col gap-2 sm:flex-row"
          >
            <input
              type="text"
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder="Append a custody note..."
              maxLength={500}
              className="flex-1 rounded-xl border border-slate-700 bg-slate-950/70 px-3.5 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={savingNote || !noteText.trim()}
              className="rounded-xl border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-slate-700 disabled:opacity-50"
            >
              {savingNote ? 'Saving...' : 'Add Note'}
            </button>
          </form>
          {noteError && (
            <p className="mt-1.5 text-xs text-rose-300">{noteError}</p>
          )}
        </div>
      )}
    </section>
  );
}
