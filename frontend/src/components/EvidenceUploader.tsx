import { useRef, useState } from 'react';
import { uploadEvidence } from '../api/client';
import type { AppMode, EvidenceIngestResponse } from '../types/api';

interface EvidenceUploaderProps {
  mode: AppMode;
  onUploaded: (evidence: EvidenceIngestResponse) => void;
}

const ACCEPTED_TYPES = '.jpg,.jpeg,.png,.webp,.tif,.tiff,.pdf';

export function EvidenceUploader({ mode, onUploaded }: EvidenceUploaderProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [notes, setNotes] = useState('');
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedFile) {
      setError('Choose an image or PDF file first.');
      return;
    }

    setUploading(true);
    setError(null);
    try {
      const registered = await uploadEvidence(selectedFile, mode, notes);
      setSelectedFile(null);
      setNotes('');
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      onUploaded(registered);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Upload failed. Check that the local server is running.'
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6 sm:p-8">
      <div>
        {mode === 'public' && (
          <p className="text-xs font-medium uppercase tracking-wider text-sky-400">
            Step 1 · Upload a File
          </p>
        )}
        <h2 className="mt-1 text-lg font-semibold text-white">
          {mode === 'public'
            ? 'Choose an image or PDF to check'
            : 'Register New Evidence (Evidence Vault)'}
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          {mode === 'public'
            ? 'Supports JPEG, PNG, WebP, or TIFF photos (up to 25 MB) and PDFs (up to 50 MB). Your file stays on your computer.'
            : 'Validated by magic-byte signature and content structure (images max 25 MB, PDFs max 50 MB). Stored under a UUID filename.'}
        </p>
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
        <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/60 p-5">
          <label
            htmlFor="evidence-file-input"
            className="block text-sm font-medium text-slate-200"
          >
            {mode === 'public' ? 'Pick a file from your device' : 'Select image or PDF'}
          </label>
          <input
            ref={fileInputRef}
            id="evidence-file-input"
            type="file"
            accept={ACCEPTED_TYPES}
            onChange={(e) => {
              setSelectedFile(e.target.files?.[0] ?? null);
              setError(null);
            }}
            className="mt-2.5 block w-full text-sm text-slate-300 file:mr-4 file:rounded-lg file:border-0 file:bg-slate-800 file:px-4 file:py-2 file:text-sm file:font-medium file:text-slate-100 hover:file:bg-slate-700"
          />
          {selectedFile && (
            <p className="mt-2.5 text-xs text-slate-400">
              Ready:{' '}
              <span className="font-medium text-slate-200">
                {selectedFile.name}
              </span>{' '}
              ({selectedFile.size.toLocaleString()} bytes)
            </p>
          )}
        </div>

        {mode === 'professional' && (
          <div>
            <label
              htmlFor="evidence-notes"
              className="block text-sm font-medium text-slate-200"
            >
              Intake notes (optional)
            </label>
            <textarea
              id="evidence-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Source channel, requester reference, or handling context..."
              maxLength={2000}
              className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950/70 px-3.5 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <p className="text-xs text-slate-500">
            {mode === 'public'
              ? 'Nothing is uploaded to the internet.'
              : 'Original bytes are preserved; SHA-256 computed while streaming.'}
          </p>
          <button
            type="submit"
            disabled={uploading || !selectedFile}
            className={`rounded-xl px-5 py-2.5 text-sm font-semibold shadow-sm transition disabled:cursor-not-allowed disabled:opacity-50 ${
              mode === 'public'
                ? 'bg-sky-500 text-slate-950 hover:bg-sky-400'
                : 'bg-emerald-500 text-slate-950 hover:bg-emerald-400'
            }`}
          >
            {uploading
              ? 'Uploading...'
              : mode === 'public'
                ? 'Upload File'
                : 'Register Evidence'}
          </button>
        </div>
      </form>
    </section>
  );
}
