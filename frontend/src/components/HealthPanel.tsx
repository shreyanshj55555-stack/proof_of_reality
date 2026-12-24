import { useCallback, useEffect, useState } from 'react';
import { API_BASE_URL, fetchHealth } from '../api/client';
import type { AppMode, HealthResponse } from '../types/api';

interface HealthPanelProps {
  mode: AppMode;
}

function formatMegabytes(bytes: number): string {
  return `${Math.round(bytes / (1024 * 1024))} MB`;
}

function formatMegapixels(pixels: number): string {
  return `${(pixels / 1_000_000).toFixed(0)} MP`;
}

export function HealthPanel({ mode }: HealthPanelProps) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(
        err instanceof Error
          ? err.message
          : 'Could not reach the local FastAPI backend.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">Local System Health</h2>
          <p className="text-xs text-slate-400">
            Checking <code className="text-slate-300">{API_BASE_URL}/health</code>
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadHealth()}
          className="rounded-md border border-slate-700 px-3 py-1.5 text-sm text-slate-200 transition hover:bg-slate-800"
        >
          {loading ? 'Checking...' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-200">
          <p className="font-medium">Backend is not reachable yet.</p>
          <p className="mt-1 text-amber-100/90">
            Start FastAPI locally on port 8000, then click Refresh. ({error})
          </p>
        </div>
      )}

      {health && (
        <div className="mt-5 space-y-5">
          <div className="flex flex-wrap items-center gap-3">
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-wide ${
                health.status === 'ok'
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-amber-500/20 text-amber-300'
              }`}
            >
              Status: {health.status}
            </span>
            <span className="text-sm text-slate-300">
              {health.app_name} v{health.version}
            </span>
            <span className="text-sm text-slate-400">
              Database:{' '}
              <strong
                className={
                  health.database.status === 'connected'
                    ? 'text-emerald-300'
                    : 'text-rose-300'
                }
              >
                {health.database.status}
              </strong>
            </span>
          </div>

          {mode === 'professional' && health.database.error && (
            <p className="text-xs text-rose-300">{health.database.error}</p>
          )}

          <div>
            <h3 className="text-sm font-medium text-slate-200">
              Local Tool Availability
            </h3>
            <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(health.tools).map(([name, tool]) => (
                <div
                  key={name}
                  className="rounded-lg border border-slate-800 bg-slate-950/60 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium capitalize text-slate-100">
                      {name}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 text-xs font-medium ${
                        tool.available
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : tool.required
                            ? 'bg-rose-500/20 text-rose-300'
                            : 'bg-slate-700/70 text-slate-300'
                      }`}
                    >
                      {tool.available
                        ? 'Available'
                        : tool.required
                          ? 'Missing'
                          : 'Optional'}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {tool.version
                      ? `Version: ${tool.version}`
                      : 'Version unavailable'}
                  </p>
                  {tool.details && (
                    <p className="mt-1 text-xs text-slate-500">{tool.details}</p>
                  )}
                </div>
              ))}
            </div>
          </div>

          {mode === 'professional' && (
            <div>
              <h3 className="text-sm font-medium text-slate-200">
                Configured MVP Resource Limits
              </h3>
              <dl className="mt-2 grid gap-2 text-xs text-slate-300 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-slate-400">Max image upload</dt>
                  <dd className="mt-0.5 font-medium">
                    {formatMegabytes(health.limits.max_image_bytes)}
                  </dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-slate-400">Max image pixels</dt>
                  <dd className="mt-0.5 font-medium">
                    {formatMegapixels(health.limits.max_image_pixels)}
                  </dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-slate-400">Max PDF upload</dt>
                  <dd className="mt-0.5 font-medium">
                    {formatMegabytes(health.limits.max_pdf_bytes)}
                  </dd>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                  <dt className="text-slate-400">PDF thumbnail cap</dt>
                  <dd className="mt-0.5 font-medium">
                    First {health.limits.max_pdf_thumbnail_pages} pages (
                    {health.limits.max_pdf_render_dpi} DPI)
                  </dd>
                </div>
              </dl>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
