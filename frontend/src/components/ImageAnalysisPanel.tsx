import { useCallback, useEffect, useState } from 'react';
import {
  fetchImageAnalysis,
  getArtifactUrl,
  runImageAnalysis,
} from '../api/client';
import type {
  AppMode,
  EvidenceType,
  FindingStatus,
  ImageAnalysisResponse,
} from '../types/api';

interface ImageAnalysisPanelProps {
  evidenceId: string;
  evidenceType: EvidenceType;
  mode: AppMode;
  onAnalysisCompleted: (evidenceId: string) => Promise<void>;
}

function findingBadgeClass(status: FindingStatus): string {
  switch (status) {
    case 'pass':
      return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30';
    case 'warning':
      return 'bg-amber-500/20 text-amber-300 border-amber-500/30';
    case 'error':
      return 'bg-rose-500/20 text-rose-300 border-rose-500/30';
    default:
      return 'bg-slate-700/70 text-slate-200 border-slate-600';
  }
}

export function ImageAnalysisPanel({
  evidenceId,
  evidenceType,
  mode,
  onAnalysisCompleted,
}: ImageAnalysisPanelProps) {
  const [analysis, setAnalysis] = useState<ImageAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSupported = evidenceType === 'image' || evidenceType === 'pdf';

  const loadExisting = useCallback(async () => {
    if (!isSupported) {
      setAnalysis(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const existing = await fetchImageAnalysis(evidenceId, mode);
      setAnalysis(existing);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Could not load forensic analysis.'
      );
    } finally {
      setLoading(false);
    }
  }, [evidenceId, isSupported, mode]);

  useEffect(() => {
    void loadExisting();
  }, [loadExisting]);

  const handleRunAnalysis = async (forceRerun: boolean) => {
    setRunning(true);
    setError(null);
    try {
      const result = await runImageAnalysis(evidenceId, mode, forceRerun);
      setAnalysis(result);
      await onAnalysisCompleted(evidenceId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Forensic analysis failed.');
    } finally {
      setRunning(false);
    }
  };

  if (!isSupported) {
    return (
      <div className="mt-5 rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-xs text-slate-400">
        <p className="font-semibold text-slate-200">
          Reality Check — Forensic Analysis
        </p>
        <p className="mt-1">
          This record is a <strong>{evidenceType.toUpperCase()}</strong> file.
          Only Image and PDF forensics are currently supported.
        </p>
      </div>
    );
  }

  const exifEntries = analysis ? Object.entries(analysis.exif_metadata) : [];
  const pdfMetaEntries = analysis ? Object.entries(analysis.pdf_metadata) : [];
  const pdfStructEntries = analysis ? Object.entries(analysis.pdf_structure) : [];
  const isPdf = evidenceType === 'pdf';

  return (
    <div className="mt-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-white">
            {isPdf
              ? 'Reality Check — PDF Forensics'
              : 'Reality Check — Image Forensics'}
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            {isPdf
              ? 'Local PyMuPDF inspection. Verifies stored SHA-256 before running; renders previews safely without running active scripts.'
              : 'Local Pillow + OpenCV inspection. Verifies stored SHA-256 before running; never modifies original vault bytes.'}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleRunAnalysis(Boolean(analysis))}
          disabled={running}
          className="rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
        >
          {running
            ? 'Analyzing...'
            : analysis
              ? isPdf
                ? 'Re-run PDF Analysis'
                : 'Re-run Image Analysis'
              : isPdf
                ? 'Run PDF Analysis'
                : 'Run Image Analysis'}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          {error}
        </div>
      )}

      {loading && !analysis && (
        <p className="text-sm text-slate-400">
          Checking for existing analysis…
        </p>
      )}

      {!loading && !analysis && !error && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-5 text-sm text-slate-400">
          {isPdf
            ? 'No PDF analysis has been run on this file yet. Click Run PDF Analysis to inspect metadata, document structure, incremental updates, attachments, scripts, signatures, and page previews.'
            : 'No image analysis has been run on this file yet. Click Run Image Analysis to inspect EXIF metadata, dimensions, perceptual hash, and JPEG ELA.'}
        </div>
      )}

      {analysis && (
        <div className="space-y-5">
          {/* Summary + Honest Limitations */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="rounded-full border border-sky-500/30 bg-sky-500/15 px-2.5 py-0.5 text-xs font-medium text-sky-200">
                {analysis.authenticity_label.replace(/_/g, ' ')}
              </span>
              <span className="font-mono text-xs text-slate-400">
                Completed: {analysis.run.completed_at || analysis.run.started_at}{' '}
                · Integrity: {analysis.integrity_status}
              </span>
            </div>
            <p className="mt-2.5 text-sm text-slate-100">
              {analysis.summary_technical}
            </p>
            <p className="mt-2.5 rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-xs leading-relaxed text-slate-400">
              <strong className="text-slate-300">Limitations: </strong>
              {analysis.limitations_note}
            </p>
          </div>

          {/* Image-specific Properties, pHash, EXIF */}
          {!isPdf && (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Image Properties &amp; Encoding
                  </h4>
                  <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                    {Object.entries(analysis.image_properties).map(([k, v]) => (
                      <div key={k} className="contents">
                        <dt className="text-slate-400">{k}</dt>
                        <dd className="break-all font-mono text-slate-200">{v}</dd>
                      </div>
                    ))}
                  </dl>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Perceptual Hash (pHash)
                  </h4>
                  <p className="mt-3 break-all font-mono text-sm text-emerald-300">
                    {analysis.phash || 'Unavailable'}
                  </p>
                  {analysis.phash_note && (
                    <p className="mt-2 text-xs leading-relaxed text-slate-400">
                      {analysis.phash_note}
                    </p>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  EXIF Metadata ({exifEntries.length} tags)
                </h4>
                {exifEntries.length === 0 ? (
                  <p className="mt-2.5 text-xs text-slate-400">
                    No EXIF tags found inside this image. Missing metadata is very
                    common and is not proof of manipulation.
                  </p>
                ) : (
                  <div className="mt-3 max-h-64 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="py-2 pr-4 font-medium">Tag</th>
                          <th className="py-2 font-medium">Value</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {exifEntries.map(([k, v]) => (
                          <tr key={k}>
                            <td className="py-2 pr-4 font-mono text-slate-300">
                              {k}
                            </td>
                            <td className="break-all py-2 text-slate-200">{v}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          )}

          {/* PDF-specific Structure & Metadata */}
          {isPdf && (
            <>
              {pdfStructEntries.length > 0 && (
                <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    PDF Structure &amp; Objects
                  </h4>
                  <dl className="mt-3 grid gap-x-6 gap-y-2 text-xs sm:grid-cols-2">
                    {pdfStructEntries.map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3 border-b border-slate-800/50 pb-1">
                        <dt className="text-slate-400">{k}</dt>
                        <dd className="break-all text-right font-mono text-slate-200">
                          {v}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}

              <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  PDF Metadata ({pdfMetaEntries.length} fields)
                </h4>
                {pdfMetaEntries.length === 0 ? (
                  <p className="mt-2.5 text-xs text-slate-400">
                    No populated PDF Info metadata fields found.
                  </p>
                ) : (
                  <div className="mt-3 max-h-64 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-slate-400">
                          <th className="py-2 pr-4 font-medium">Field</th>
                          <th className="py-2 font-medium">Value</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {pdfMetaEntries.map(([k, v]) => (
                          <tr key={k}>
                            <td className="py-2 pr-4 font-mono text-slate-300">
                              {k}
                            </td>
                            <td className="break-all py-2 text-slate-200">{v}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          )}

          {/* Derived Artifacts (JPEG ELA or PDF Page Previews) */}
          {analysis.artifacts.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  {isPdf
                    ? `PDF Page Previews (${analysis.artifacts.length})`
                    : 'Error Level Analysis (ELA) Preview'}
                </h4>
                <span className="rounded border border-amber-500/30 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-medium text-amber-200">
                  Derived Visualization — Not Original Evidence
                </span>
              </div>
              <div
                className={
                  isPdf
                    ? 'mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3'
                    : 'mt-3 space-y-3'
                }
              >
                {analysis.artifacts.map((art) => (
                  <div
                    key={art.id}
                    className="rounded-lg border border-slate-800 bg-slate-900/50 p-2.5"
                  >
                    <img
                      src={getArtifactUrl(art.id)}
                      alt={art.caption}
                      className="max-h-72 w-full rounded border border-slate-800 bg-black object-contain"
                    />
                    <p className="mt-2 text-[11px] text-slate-300">{art.caption}</p>
                  </div>
                ))}
              </div>
              {!isPdf && (
                <p className="mt-2 text-xs text-slate-500">
                  Bright edges, text, or gradients occur naturally in genuine
                  JPEGs. ELA cannot independently prove manipulation.
                </p>
              )}
            </div>
          )}

          {/* Structured Findings */}
          <div>
            <h4 className="text-sm font-semibold text-white">
              Forensic Findings ({analysis.findings.length})
            </h4>
            <div className="mt-3 space-y-3">
              {analysis.findings.map((f) => (
                <article
                  key={f.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-slate-400">
                        {f.finding_code}
                      </span>
                      <span className="font-semibold text-slate-100">
                        {f.title}
                      </span>
                    </div>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase ${findingBadgeClass(f.status)}`}
                    >
                      {f.status}
                    </span>
                  </div>

                  <p className="mt-1 font-mono text-[11px] text-slate-500">
                    Test: {f.test_name} · Rule: {f.rule_id}
                  </p>
                  <p className="mt-2 leading-relaxed text-slate-200">
                    {f.observation}
                  </p>
                  <p className="mt-1.5 leading-relaxed text-slate-400">
                    <strong className="text-slate-300">Explanation: </strong>
                    {f.explanation}
                  </p>
                  <p className="mt-1.5 leading-relaxed text-slate-400">
                    <strong className="text-slate-300">
                      Possible benign explanations:{' '}
                    </strong>
                    {f.benign_explanation}
                  </p>
                  <p className="mt-1.5 leading-relaxed text-slate-500">
                    <strong className="text-slate-400">Limitations: </strong>
                    {f.limitations}
                  </p>
                  {f.artifact_url && (
                    <p className="mt-1.5 font-mono text-[11px] text-sky-400">
                      Supporting artifact: {f.artifact_id}
                    </p>
                  )}
                </article>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
