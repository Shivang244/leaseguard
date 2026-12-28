import { useEffect, useRef, useState } from "react";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { ClauseFlag } from "../types";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorker;

interface Props {
  pdfUrl: string;
  flags: ClauseFlag[];
  selectedFlagId: string;
  onSelectFlag: (id: string) => void;
}

export function PdfViewer({ pdfUrl, flags, selectedFlagId, onSelectFlag }: Props) {
  const [pageCount, setPageCount] = useState(0);
  const [error, setError] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const [rendered, setRendered] = useState<number[]>([]);

  useEffect(() => {
    let cancelled = false;
    setError("");
    setRendered([]);

    (async () => {
      try {
        const doc = await pdfjsLib.getDocument(pdfUrl).promise;
        if (cancelled) return;
        setPageCount(doc.numPages);
        const pages = Array.from({ length: doc.numPages }, (_, i) => i + 1);
        setRendered(pages);

        // Wait a tick for canvas nodes to mount
        await new Promise((r) => setTimeout(r, 30));
        for (const pNum of pages) {
          if (cancelled) return;
          const page = await doc.getPage(pNum);
          const viewport = page.getViewport({ scale: 1.6 });
          const canvas = document.getElementById(`lg-canvas-${pNum}`) as HTMLCanvasElement | null;
          if (!canvas) continue;
          canvas.width = viewport.width;
          canvas.height = viewport.height;
          const ctx = canvas.getContext("2d");
          if (ctx) {
            await page.render({ canvasContext: ctx, viewport }).promise;
          }
        }
      } catch (err) {
        if (!cancelled) setError(String(err));
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [pdfUrl]);

  if (error) {
    return <div className="panel" style={{ color: "var(--high)" }}>Could not render PDF: {error}</div>;
  }

  return (
    <div ref={containerRef}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.65rem", fontSize: "0.8rem", color: "var(--muted)" }}>
        <span>Original PDF with risk bounding-box overlays ({pageCount || "…"} page{pageCount === 1 ? "" : "s"})</span>
        <span className="mono">Click any box to inspect →</span>
      </div>
      {rendered.map((pNum) => {
        const pageFlags = flags.filter((f) => f.page === pNum);
        return (
          <div key={pNum} className="pdf-page-wrap">
            <canvas id={`lg-canvas-${pNum}`} />
            {pageFlags.map((f) => (
              <div
                key={f.id}
                role="button"
                tabIndex={0}
                title={`${f.severity.toUpperCase()}: ${f.title}`}
                className={`bbox-overlay ${f.severity} ${selectedFlagId === f.id ? "selected" : ""}`}
                style={{
                  left: `${f.bbox.x0 * 100}%`,
                  top: `${f.bbox.y0 * 100}%`,
                  width: `${Math.max(0.08, f.bbox.x1 - f.bbox.x0) * 100}%`,
                  height: `${Math.max(0.025, f.bbox.y1 - f.bbox.y0) * 100}%`,
                }}
                onClick={() => onSelectFlag(f.id)}
                onKeyDown={(e) => e.key === "Enter" && onSelectFlag(f.id)}
              />
            ))}
          </div>
        );
      })}
    </div>
  );
}
