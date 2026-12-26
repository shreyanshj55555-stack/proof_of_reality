import type {
  ApiErrorEnvelope,
  AppMode,
  CustodyEvent,
  CustodyHistoryResponse,
  EvidenceDetailResponse,
  EvidenceIngestResponse,
  EvidenceListResponse,
  HealthResponse,
  ImageAnalysisResponse,
  IntegrityVerificationResponse,
} from '../types/api';

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000/api/v1';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '') || DEFAULT_API_BASE_URL;

export class ApiClientError extends Error {
  code: string;
  status: number;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
  }
}

async function parseJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let code = 'HTTP_ERROR';
    let message = `Request failed with HTTP ${response.status}`;
    try {
      const data = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (data.error?.message) {
        message = data.error.message;
        code = data.error.code || code;
      }
    } catch {
      // Fall back to generic HTTP status message
    }
    throw new ApiClientError(response.status, code, message);
  }
  return (await response.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  return parseJsonOrThrow<HealthResponse>(response);
}

export async function uploadEvidence(
  file: File,
  mode: AppMode,
  notes: string
): Promise<EvidenceIngestResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('mode', mode);
  if (notes.trim()) {
    formData.append('notes', notes.trim());
  }

  const response = await fetch(`${API_BASE_URL}/evidence`, {
    method: 'POST',
    body: formData,
  });
  return parseJsonOrThrow<EvidenceIngestResponse>(response);
}

export async function fetchEvidenceList(
  limit = 50,
  offset = 0
): Promise<EvidenceListResponse> {
  const response = await fetch(
    `${API_BASE_URL}/evidence?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    }
  );
  return parseJsonOrThrow<EvidenceListResponse>(response);
}

export async function fetchEvidenceDetail(
  evidenceId: string
): Promise<EvidenceDetailResponse> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    }
  );
  return parseJsonOrThrow<EvidenceDetailResponse>(response);
}

export async function verifyEvidenceIntegrity(
  evidenceId: string
): Promise<IntegrityVerificationResponse> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/verify-integrity`,
    {
      method: 'POST',
      headers: { Accept: 'application/json' },
    }
  );
  return parseJsonOrThrow<IntegrityVerificationResponse>(response);
}

export async function fetchCustodyHistory(
  evidenceId: string
): Promise<CustodyHistoryResponse> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/dna/events`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    }
  );
  return parseJsonOrThrow<CustodyHistoryResponse>(response);
}

export async function addCustodyNote(
  evidenceId: string,
  summary: string
): Promise<CustodyEvent> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/dna/events`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({ summary, details: {} }),
    }
  );
  return parseJsonOrThrow<CustodyEvent>(response);
}

export function getEvidenceDownloadUrl(evidenceId: string): string {
  return `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/download`;
}

export async function runImageAnalysis(
  evidenceId: string,
  mode: AppMode,
  forceRerun = false
): Promise<ImageAnalysisResponse> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/analyze?mode=${encodeURIComponent(mode)}`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({ force_rerun: forceRerun }),
    }
  );
  return parseJsonOrThrow<ImageAnalysisResponse>(response);
}

export async function fetchImageAnalysis(
  evidenceId: string,
  mode: AppMode
): Promise<ImageAnalysisResponse | null> {
  const response = await fetch(
    `${API_BASE_URL}/evidence/${encodeURIComponent(evidenceId)}/analysis?mode=${encodeURIComponent(mode)}`,
    {
      method: 'GET',
      headers: { Accept: 'application/json' },
    }
  );
  if (response.status === 404) {
    return null;
  }
  return parseJsonOrThrow<ImageAnalysisResponse>(response);
}

export function getArtifactUrl(artifactId: string): string {
  return `${API_BASE_URL}/artifacts/${encodeURIComponent(artifactId)}`;
}
