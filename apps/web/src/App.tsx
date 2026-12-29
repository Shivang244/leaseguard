import { useEffect, useState } from "react";
import { Check, Copy, FileText, History, ShieldAlert, Trash2, UploadCloud } from "lucide-react";
import { PdfViewer } from "./components/PdfViewer";
import type { ClauseFlag, ReviewRecord, SampleDoc } from "./types";

type View = "upload" | "review" | "history";

export default function App() {
  const [view, setView] = useState<View>("upload");
  const [samples, setSamples] = useState<SampleDoc[]>([]);
  const [reviews, setReviews] = useState<ReviewRecord[]>([]);
  const [active, setActive] = useState<ReviewRecord | null>(null);
  const [selectedFlagId, setSelectedFlagId] = useState<string>("");
  const [sevFilter, setSevFilter] = useState<"all" | "high" | "medium" | "low">("all");
  const [docType, setDocType] = useState("lease");
  const [loading, setLoading] = useState(false);
  const [drag, setDrag] = useState(false);
  const [copiedId, setCopiedId] = useState("");
  const [err, setErr] = useState("");

  const loadAll = async () => {
    const [s, r] = await Promise.all([
      fetch("/api/samples").then((x) => x.json()),
      fetch("/api/reviews").then((x) => x.json()),
    ]);
    setSamples(s);
    setReviews(r);
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const openReview = (rec: ReviewRecord) => {
    setActive(rec);
    setSelectedFlagId(rec.flags[0]?.id ?? "");
    setSevFilter("all");
    setView("review");
  };

  const runSample = async (id: string) => {
    setLoading(true);
    setErr("");
    try {
      const rec: ReviewRecord = await fetch(`/api/samples/${id}/review`, { method: "POST" }).then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      });
      await loadAll();
      openReview(rec);
    } catch (e) {
      setErr(String(e));
    } finally {
      setLoading(false);
    }
  };

  const uploadFile = async (file: File) => {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErr("Please select a PDF file.");
      return;
    }
    setLoading(true);
    setErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const rec: ReviewRecord = await fetch(`/api/uploads/direct?doc_type=${encodeURIComponent(docType)}`, {
        method: "POST",
        body: fd,
      }).then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      });
      await loadAll();
      openReview(rec);
    } catch (e) {
      setErr(String(e));
    } finally {
      setLoading(false);
    }
  };

  const deleteReview = async (id: string) => {
    await fetch(`/api/reviews/${id}`, { method: "DELETE" });
    await loadAll();
    if (active?.review_id === id) {
      setActive(null);
      setView("upload");
    }
  };

  const copyRewrite = (f: ClauseFlag) => {
    void navigator.clipboard.writeText(f.suggested_rewrite);
    setCopiedId(f.id);
    setTimeout(() => setCopiedId(""), 1800);
  };

  const scoreColor = (s: number) => (s >= 60 ? "var(--high)" : s >= 30 ? "var(--med)" : "var(--safe)");
  const filteredFlags = (active?.flags ?? []).filter((f) => sevFilter === "all" || f.severity === sevFilter);

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">LG</div>
          <div>
            <div>LeaseGuard</div>
            <div style={{ fontSize: "0.68rem", color: "var(--muted)", fontWeight: 500 }} className="mono">
              AWS Serverless + EC2 · ap-south-1
            </div>
          </div>
        </div>
        <nav className="nav">
          <button className={`nav-btn ${view === "upload" ? "active" : ""}`} onClick={() => setView("upload")}>
            <UploadCloud size={15} /> Upload
          </button>
          <button className={`nav-btn ${view === "review" ? "active" : ""}`} disabled={!active} onClick={() => setView("review")}>
            <ShieldAlert size={15} /> Review
          </button>
          <button className={`nav-btn ${view === "history" ? "active" : ""}`} onClick={() => setView("history")}>
            <History size={15} /> History ({reviews.length})
          </button>
        </nav>
      </header>

      <main className="container">
        {view === "upload" && (
          <>
            <div className="hero">
              <span className="badge safe">Zero-Retention 24h TTL · No Sign-Up Needed</span>
              <h1>Catch Hidden Traps Before You Sign</h1>
              <p>
                Upload an apartment lease, job offer letter, or freelance NDA. LeaseGuard highlights risky clauses
                directly on the PDF with plain-English explanations and ready-to-send negotiation rewrites.
              </p>
            </div>

            <div className="pipeline-strip">
              <span className="badge">S3 Presigned PUT</span>
              <span>→</span>
              <span className="badge">SQS + DLQ</span>
              <span>→</span>
              <span className="badge">EC2 PyMuPDF/OCR</span>
              <span>→</span>
              <span className="badge">Step Functions + Lambda</span>
              <span>→</span>
              <span className="badge">DynamoDB TTL</span>
            </div>

            <div
              className={`dropzone ${drag ? "drag" : ""}`}
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                const f = e.dataTransfer.files[0];
                if (f) void uploadFile(f);
              }}
            >
              <UploadCloud size={34} style={{ color: "var(--accent)", marginBottom: "0.6rem" }} />
              <div style={{ fontWeight: 700, fontSize: "1.05rem", marginBottom: "0.3rem" }}>
                {loading ? "Extracting PDF & analyzing clauses…" : "Drop your PDF contract here"}
              </div>
              <p style={{ fontSize: "0.84rem", color: "var(--muted)", marginBottom: "1rem" }}>
                Encrypted vault · auto-purged in 24 hours · max 15 MB
              </p>
              <div style={{ display: "flex", gap: "0.6rem", justifyContent: "center", flexWrap: "wrap", alignItems: "center" }}>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  style={{ padding: "0.48rem 0.7rem", borderRadius: 8, background: "var(--surface-2)", color: "var(--text)", border: "1px solid var(--border)" }}
                >
                  <option value="lease">Apartment Lease</option>
                  <option value="offer_letter">Job Offer Letter</option>
                  <option value="contract_nda">Freelance NDA / Contract</option>
                </select>
                <label className="btn primary">
                  Choose PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    hidden
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void uploadFile(f);
                    }}
                  />
                </label>
              </div>
              {err && <div style={{ color: "var(--high)", fontSize: "0.84rem", marginTop: "0.8rem" }}>{err}</div>}
            </div>

            <div style={{ textAlign: "center", fontSize: "0.78rem", color: "var(--muted)", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em", marginBottom: "0.85rem" }}>
              Or Try a Sample Contract Instantly
            </div>
            <div className="samples-grid">
              {samples.map((s) => (
                <button key={s.id} className="sample-card" disabled={loading} onClick={() => void runSample(s.id)}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%" }}>
                    <FileText size={18} style={{ color: "var(--accent)" }} />
                    <span className="badge">{s.doc_type}</span>
                  </div>
                  <h3>{s.title}</h3>
                  <p>{s.subtitle}</p>
                </button>
              ))}
            </div>
          </>
        )}

        {view === "review" && active && (
          <>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "1rem" }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.25rem" }}>{active.filename}</h2>
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginTop: "0.3rem" }}>
                  <span className="badge">{active.doc_type}</span>
                  <span className="badge safe">OCR: {active.ocr_engine || "pymupdf"}</span>
                  <span className="badge">{active.llm_provider}</span>
                  <span className="badge">TTL: 24h auto-purge</span>
                </div>
              </div>
              <button className="btn danger" onClick={() => void deleteReview(active.review_id)}>
                <Trash2 size={14} /> Delete Document Now
              </button>
            </div>

            <div className="split-review">
              <div className="panel">
                <PdfViewer
                  pdfUrl={active.pdf_url}
                  flags={filteredFlags}
                  selectedFlagId={selectedFlagId}
                  onSelectFlag={setSelectedFlagId}
                />
              </div>

              <div className="panel">
                <div className="score-header">
                  <div className="score-ring" style={{ borderColor: scoreColor(active.risk_score), color: scoreColor(active.risk_score) }}>
                    {active.risk_score}
                  </div>
                  <div>
                    <div style={{ fontWeight: 800, fontSize: "1.02rem" }}>
                      {active.risk_score >= 60 ? "High Risk — Negotiate First" : active.risk_score >= 30 ? "Moderate Risk" : "Low Risk"}
                    </div>
                    <p style={{ margin: "0.2rem 0 0", fontSize: "0.82rem", color: "var(--muted)" }}>{active.summary}</p>
                  </div>
                </div>

                <div className="filter-row">
                  {(["all", "high", "medium", "low"] as const).map((k) => (
                    <button key={k} className={`btn ${sevFilter === k ? "primary" : ""}`} style={{ padding: "0.3rem 0.7rem", fontSize: "0.76rem" }} onClick={() => setSevFilter(k)}>
                      {k === "all" ? `All (${active.flags.length})` : `${k} (${active.flags.filter((f) => f.severity === k).length})`}
                    </button>
                  ))}
                </div>

                {filteredFlags.map((f) => (
                  <div
                    key={f.id}
                    className={`flag-card ${selectedFlagId === f.id ? "selected" : ""}`}
                    onClick={() => setSelectedFlagId(f.id)}
                  >
                    <div className="flag-title">
                      <span>{f.title}</span>
                      <span className={`badge ${f.severity}`}>{f.severity} · P{f.page}</span>
                    </div>
                    <p style={{ margin: "0 0 0.45rem", fontSize: "0.81rem", color: "var(--muted)" }}>{f.explanation}</p>
                    <div className="rewrite-box">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.25rem" }}>
                        <strong style={{ fontSize: "0.72rem", color: "var(--safe)" }}>SUGGESTED REWRITE</strong>
                        <button
                          className="btn"
                          style={{ padding: "0.18rem 0.48rem", fontSize: "0.7rem" }}
                          onClick={(e) => { e.stopPropagation(); copyRewrite(f); }}
                        >
                          {copiedId === f.id ? <><Check size={12} /> Copied</> : <><Copy size={12} /> Copy</>}
                        </button>
                      </div>
                      {f.suggested_rewrite}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {view === "history" && (
          <div className="panel">
            <h2 style={{ margin: "0 0 0.85rem", fontSize: "1.15rem" }}>Recent Reviews (24h Ephemeral History)</h2>
            {reviews.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No reviews yet. Upload a PDF or click a sample contract.</p>
            ) : (
              <table>
                <thead>
                  <tr><th>Document</th><th>Type</th><th>Risk</th><th>Flags</th><th>Analyzer</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {reviews.map((r) => (
                    <tr key={r.review_id}>
                      <td><strong>{r.filename}</strong></td>
                      <td><span className="badge">{r.doc_type}</span></td>
                      <td className="mono" style={{ fontWeight: 700, color: scoreColor(r.risk_score) }}>{r.risk_score}/100</td>
                      <td className="mono">{r.flags.length}</td>
                      <td className="mono" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>{r.llm_provider}</td>
                      <td style={{ display: "flex", gap: "0.4rem" }}>
                        <button className="btn" onClick={() => openReview(r)}>Open</button>
                        <button className="btn danger" onClick={() => void deleteReview(r.review_id)}>Delete</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
