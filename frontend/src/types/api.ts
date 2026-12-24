export type AppMode = 'public' | 'professional';

export interface DatabaseStatus {
  status: 'connected' | 'error';
  path: string;
  error: string | null;
}

export interface ToolStatus {
  available: boolean;
  required: boolean;
  version: string | null;
  details: string | null;
}

export interface LimitsStatus {
  max_image_bytes: number;
  max_image_pixels: number;
  max_pdf_bytes: number;
  max_pdf_pages_processed: number;
  max_pdf_thumbnail_pages: number;
  max_pdf_render_dpi: number;
  pdf_processing_timeout_seconds: number;
  exiftool_timeout_seconds: number;
}

export interface HealthResponse {
  status: 'ok' | 'degraded';
  app_name: string;
  version: string;
  environment: string;
  database: DatabaseStatus;
  limits: LimitsStatus;
  tools: Record<string, ToolStatus>;
}
