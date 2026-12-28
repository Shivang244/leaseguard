export interface BoundingBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface ClauseFlag {
  id: string;
  category: string;
  title: string;
  severity: "high" | "medium" | "low";
  page: number;
  bbox: BoundingBox;
  excerpt: string;
  explanation: string;
  suggested_rewrite: string;
}

export interface ReviewRecord {
  review_id: string;
  owner_id: string;
  filename: string;
  doc_type: string;
  status: "PENDING" | "EXTRACTING" | "ANALYZING" | "READY" | "FAILED";
  page_count: number;
  risk_score: number;
  summary: string;
  llm_provider: string;
  ocr_engine: string;
  flags: ClauseFlag[];
  error_message?: string | null;
  created_at: string;
  expires_at_epoch: number;
  pdf_url: string;
}

export interface SampleDoc {
  id: string;
  filename: string;
  title: string;
  doc_type: string;
  subtitle: string;
}
