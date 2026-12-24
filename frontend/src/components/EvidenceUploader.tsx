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
          : 'Upload failed. Check that the backend is running.'
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-white">
            {mode === 'public'
              ? 'Register a File to Fingerprint'
              : 'Evidence Registration (Evidence Vault)'}
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Supported: JPEG, PNG, WebP, TIFF images (max 25 MB) and PDFs (max 50
            MB). Files are validated by actual signature and content, not just
            extension or browser MIME type.
          </p>
        </div>
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
        <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/60 p-4">
          <label
            htmlFor="evidence-file-input"
            className="block text-sm font-medium text-slate-200"
          >
            Select image or PDF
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
            className="mt-2 block w-full text-sm text-slate-300 file:mr-4 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-slate-100 hover:file:bg-slate-700"
          />
          {selectedFile && (
            <p className="mt-2 text-xs text-slate-400">
              Selected: <span className="text-slate-200">{selectedFile.name}</span>{' '}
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
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            Stored locally under a server-generated UUID filename. Original
            bytes are preserved.
          </p>
          <button
            type="submit"
            disabled={uploading || !selectedFile}
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
              mode === 'public'
                ? 'bg-sky-500 text-slate-950 hover:bg-sky-400'
                : 'bg-emerald-500 text-slate-950 hover:bg-emerald-400'
            }`}
          >
            {uploading
              ? 'Hashing & Validating...'
              : mode === 'public'
                ? 'Upload & Create Fingerprint'
                : 'Register Evidence'}
          </button>
        </div>
      </form>
    </section>
  );
}
