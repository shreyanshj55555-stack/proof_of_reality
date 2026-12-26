import { useCallback, useEffect, useState } from 'react';
import {
  fetchImageAnalysis,
  getEvidenceDownloadUrl,
  runImageAnalysis,
} from '../api/client';
import type {
  AnalysisFinding,
  EvidenceDetailResponse,
  ImageAnalysisResponse,
} from '../types/api';

interface PublicResultPanelProps {
  detail: EvidenceDetailResponse;
  onAnalysisCompleted: (evidenceId: string) => Promise<void>;
}

interface SimpleCategory {
  headline: string;
  description: string;
  badgeClass: string;
  borderClass: string;
}

function getSimpleCategory(analysis: ImageAnalysisResponse): SimpleCategory {
  if (
    analysis.authenticity_label === 'inconclusive' ||
    analysis.run.status === 'failed'
  ) {
    return {
      headline: 'Not enough information to assess.',
      description:
        'Some checks could not be completed on this file. That does not mean the image is fake — only that the automated check did not have enough readable data.',
      badgeClass: 'bg-slate-700/80 text-slate-100 border-slate-600',
      borderClass: 'border-slate-700 bg-slate-900/80',
    };
  }
  if (analysis.authenticity_label === 'review_recommended') {
    return {
      headline: 'Some details need further review.',
      description:
        'One or more details (such as dates stored inside the file) look unusual and are worth checking further. Innocent causes like device clock settings are still possible.',
      badgeClass: 'bg-amber-500/20 text-amber-200 border-amber-500/40',
      borderClass: 'border-amber-500/30 bg-amber-500/5',
    };
  }
  return {
    headline: 'No notable technical concerns found.',
    description:
      'The basic file checks ran cleanly with no unusual technical warnings. Keep in mind this cannot prove a photo is completely unedited or that a story about it is true.',
    badgeClass: 'bg-emerald-500/20 text-emerald-200 border-emerald-500/40',
    borderClass: 'border-emerald-500/30 bg-emerald-500/5',
  };
}

function friendlyFindingLabel(ruleId: string): string {
  switch (ruleId) {
    case 'IMG_PROPERTIES':
      return 'Image size and format';
    case 'IMG_EXIF_PRESENT':
    case 'IMG_EXIF_MISSING':
    case 'IMG_EXIF_PARSE_ERROR':
      return 'Camera information';
    case 'IMG_EXIF_TIMESTAMP_ORDER':
      return 'Photo dates';
    case 'IMG_PHASH':
      return 'Visual similarity fingerprint';
    case 'IMG_ELA_JPEG':
    case 'IMG_ELA_UNSUPPORTED':
      return 'JPEG compression analysis';
    case 'PDF_METADATA_PRESENT':
    case 'PDF_METADATA_MISSING':
      return 'Document details';
    case 'PDF_METADATA_DATES':
      return 'Document dates';
    case 'PDF_STRUCTURE':
      return 'Pages and layout';
    case 'PDF_INCREMENTAL_UPDATES':
      return 'Save and revision history';
    case 'PDF_EMBEDDED_FILES':
      return 'Attached files';
    case 'PDF_ACTIVE_CONTENT':
    case 'PDF_ACTIVE_CONTENT_NONE':
      return 'Interactive scripts and actions';
    case 'PDF_DIGITAL_SIGNATURES':
      return 'Digital signature check';
    case 'PDF_ENCRYPTED':
      return 'Password protection';
    default:
      return 'File check';
  }
}

function friendlyCheckSummary(finding: AnalysisFinding): string {
  switch (finding.rule_id) {
    case 'IMG_EXIF_MISSING':
      return 'No camera details were found inside this file. This is very common for images shared on messaging apps or social media.';
    case 'IMG_EXIF_PRESENT':
      return 'Camera or app details were found inside this file.';
    case 'IMG_EXIF_PARSE_ERROR':
      return 'Embedded camera details could not be read cleanly.';
    case 'IMG_PHASH':
      return 'A visual similarity fingerprint was created so similar copies can be compared later.';
    case 'IMG_ELA_JPEG':
      return 'JPEG compression analysis completed for this file.';
    case 'IMG_ELA_UNSUPPORTED':
      return 'JPEG compression analysis was skipped because this image is not a JPEG.';
    case 'PDF_METADATA_MISSING':
      return 'No author or software details were saved inside this document.';
    case 'PDF_DIGITAL_SIGNATURES':
      return finding.observation;
    default:
      return finding.observation;
  }
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function PublicResultPanel({
  detail,
  onAnalysisCompleted,
}: PublicResultPanelProps) {
  const [analysis, setAnalysis] = useState<ImageAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedHash, setCopiedHash] = useState(false);

  const isSupported =
    detail.evidence_type === 'image' || detail.evidence_type === 'pdf';

  const loadExisting = useCallback(async () => {
    if (!isSupported) {
      setAnalysis(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const existing = await fetchImageAnalysis(detail.id, 'public');
      setAnalysis(existing);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Could not load check results.'
      );
    } finally {
      setLoading(false);
    }
  }, [detail.id, isSupported]);

  useEffect(() => {
    void loadExisting();
  }, [loadExisting]);

  const handleRunCheck = async () => {
    setRunning(true);
    setError(null);
    try {
      const result = await runImageAnalysis(detail.id, 'public', Boolean(analysis));
      setAnalysis(result);
      await onAnalysisCompleted(detail.id);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Could not run the image check.'
      );
    } finally {
      setRunning(false);
    }
  };

  const handleCopyHash = async () => {
    try {
      await navigator.clipboard.writeText(detail.sha256);
      setCopiedHash(true);
      setTimeout(() => setCopiedHash(false), 1800);
    } catch {
      setCopiedHash(false);
    }
  };

  const category = analysis ? getSimpleCategory(analysis) : null;

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6 sm:p-8">
      {/* File Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-sky-400">
            Step 2 · Run &amp; Review Check
          </p>
          <h2 className="mt-1 truncate text-xl font-semibold text-white">
            {detail.original_filename}
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            {detail.evidence_type.toUpperCase()} file ·{' '}
            {formatFileSize(detail.file_size_bytes)} · Saved safely on your
            device
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {isSupported && (
            <button
              type="button"
              onClick={() => void handleRunCheck()}
              disabled={running}
              className="rounded-xl bg-sky-500 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-sm transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {running
                ? 'Checking file...'
                : analysis
                  ? detail.evidence_type === 'pdf'
                    ? 'Check Document Again'
                    : 'Check Image Again'
                  : detail.evidence_type === 'pdf'
                    ? 'Run Document Check'
                    : 'Run Image Check'}
            </button>
          )}
          <a
            href={getEvidenceDownloadUrl(detail.id)}
            className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-200 transition hover:bg-slate-800"
          >
            Download File
          </a>
        </div>
      </div>

      {error && (
        <div className="mt-5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}

      {/* Unsupported type notice */}
      {!isSupported && (
        <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/60 p-5">
          <p className="text-base font-medium text-slate-100">
            File saved with a unique fingerprint
          </p>
          <p className="mt-1.5 text-sm text-slate-300">
            Currently only images and PDF documents can be checked.
          </p>
        </div>
      )}

      {/* Waiting to run check */}
      {isSupported && !loading && !analysis && !error && (
        <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center">
          <p className="text-base font-medium text-slate-100">
            {detail.evidence_type === 'pdf'
              ? 'Your document is ready to check'
              : 'Your image is ready to check'}
          </p>
          <p className="mx-auto mt-1.5 max-w-lg text-sm text-slate-400">
            {detail.evidence_type === 'pdf'
              ? 'Click Run Document Check above to inspect the PDF details, pages, revisions, and embedded items.'
              : 'Click Run Image Check above to look at the image’s size, camera information, and compression details.'}
          </p>
        </div>
      )}

      {loading && !analysis && (
        <p className="mt-6 text-sm text-slate-400">Loading check results…</p>
      )}

      {/* Step 3: Simple, understandable result */}
      {analysis && category && (
        <div className="mt-6 space-y-6">
          <div className={`rounded-2xl border p-6 ${category.borderClass}`}>
            <span
              className={`inline-block rounded-full border px-3 py-1 text-xs font-semibold ${category.badgeClass}`}
            >
              Image Check Result
            </span>
            <h3 className="mt-3 text-xl font-semibold text-white">
              {category.headline}
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-200">
              {category.description}
            </p>
          </div>

          {/* Plain-language summary of what was checked */}
          <div>
            <h4 className="text-sm font-semibold text-slate-200">
              What we checked
            </h4>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {analysis.findings.map((finding) => (
                <div
                  key={finding.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
                >
                  <p className="text-sm font-semibold text-white">
                    {friendlyFindingLabel(finding.rule_id)}
                  </p>
                  <p className="mt-1 text-sm leading-relaxed text-slate-300">
                    {friendlyCheckSummary(finding)}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* Step 4: Expandable explanations for curious users */}
          <div className="space-y-3">
            <details className="group rounded-xl border border-slate-800 bg-slate-950/50 p-4">
              <summary className="cursor-pointer list-none text-sm font-semibold text-slate-200 flex items-center justify-between">
                <span>Want more detail about each check?</span>
                <span className="text-xs text-sky-400 group-open:hidden">
                  Show explanations
                </span>
                <span className="hidden text-xs text-sky-400 group-open:inline">
                  Hide
                </span>
              </summary>
              <div className="mt-4 space-y-4 border-t border-slate-800 pt-4">
                {analysis.findings.map((finding) => (
                  <div key={finding.id} className="text-sm">
                    <p className="font-semibold text-slate-100">
                      {friendlyFindingLabel(finding.rule_id)}
                    </p>
                    <p className="mt-1 text-slate-300">{finding.explanation}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      <strong className="text-slate-300">
                        Harmless reasons this happens:{' '}
                      </strong>
                      {finding.benign_explanation}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      <strong className="text-slate-400">Limit: </strong>
                      {finding.limitations}
                    </p>
                  </div>
                ))}
              </div>
            </details>

          <details className="group rounded-xl border border-slate-800 bg-slate-950/50 p-4">
              <summary className="cursor-pointer list-none text-sm font-semibold text-slate-200 flex items-center justify-between">
                <span>What this check can and cannot prove</span>
                <span className="text-xs text-sky-400 group-open:hidden">
                  Read more
                </span>
                <span className="hidden text-xs text-sky-400 group-open:inline">
                  Hide
                </span>
              </summary>
              <div className="mt-3 space-y-2 border-t border-slate-800 pt-3 text-sm text-slate-300">
                <p>
                  <strong className="text-sky-300">File integrity:</strong> We
                  can tell if this exact file changes after you uploaded it here.
                </p>
                <p>
                  <strong className="text-emerald-300">Editing clues:</strong>{' '}
                  Missing camera information or compression patterns are very
                  common in real photos shared online and never prove a file is
                  fake by themselves.
                </p>
                <p>
                  <strong className="text-amber-300">Real-world truth:</strong>{' '}
                  No file check can prove whether a real-world story or caption
                  about a photo is true.
                </p>
              </div>
            </details>
          </div>
          <p className="text-xs text-slate-400">
            Want to inspect camera EXIF tags, SHA-256, perceptual hash, ELA
            preview, or custody history? Switch to{' '}
            <strong className="text-slate-200">Advanced View</strong> at the top.
          </p>
        </div>
      )}

      {/* Quiet expandable file fingerprint (always available without cluttering main view) */}
      <details className="group mt-5 rounded-xl border border-slate-800/80 bg-slate-950/40 p-4">
        <summary className="cursor-pointer list-none text-xs font-medium text-slate-400 flex items-center justify-between">
          <span>File reference &amp; digital fingerprint (optional)</span>
          <span className="text-sky-400 group-open:hidden">Show</span>
          <span className="hidden text-sky-400 group-open:inline">Hide</span>
        </summary>
        <div className="mt-3 space-y-2 border-t border-slate-800 pt-3 text-xs text-slate-400">
          <p>
            Record ID: <code className="text-slate-200">{detail.id}</code>
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <span>Digital fingerprint (SHA-256):</span>
            <button
              type="button"
              onClick={() => void handleCopyHash()}
              className="rounded border border-slate-700 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-800"
            >
              {copiedHash ? 'Copied' : 'Copy'}
            </button>
          </div>
          <p className="break-all font-mono text-[11px] text-sky-300">
            {detail.sha256}
          </p>
          <p className="text-slate-500">
            This fingerprint identifies the exact file bytes stored here. It
            does not show whether the file was edited before upload.
          </p>
        </div>
      </details>
    </section>
  );
}
