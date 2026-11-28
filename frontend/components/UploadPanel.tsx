"use client";

import { useRef, useState } from "react";
import { uploadDocument, type IngestResult } from "@/lib/api";

type Item = {
  id: number;
  name: string;
  pct: number;
  state: "uploading" | "done" | "error";
  result?: IngestResult;
  error?: string;
};

const ACCEPT = ".pdf,.docx,.csv";
let nextId = 1;

export default function UploadPanel() {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const patch = (id: number, p: Partial<Item>) =>
    setItems((xs) => xs.map((x) => (x.id === id ? { ...x, ...p } : x)));

  async function upload(file: File) {
    const id = nextId++;
    setItems((xs) => [{ id, name: file.name, pct: 0, state: "uploading" }, ...xs]);
    try {
      const result = await uploadDocument(file, (pct) => patch(id, { pct }));
      patch(id, { state: "done", pct: 100, result });
    } catch (e) {
      patch(id, { state: "error", error: (e as Error).message });
    }
  }

  function onFiles(files: FileList | null) {
    if (files) Array.from(files).forEach(upload);
  }

  return (
    <section aria-label="Documents">
      <h2>Documents</h2>
      <div
        className={`drop${over ? " over" : ""}`}
        role="button"
        tabIndex={0}
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          onFiles(e.dataTransfer.files);
        }}
      >
        Drop PDF, DOCX or CSV here, or click to browse
      </div>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        onChange={(e) => {
          onFiles(e.target.files);
          e.target.value = "";
        }}
      />
      {items.map((it) => (
        <div className="upload" key={it.id}>
          <div className="name">
            <span title={it.name}>{it.name}</span>
            <span>{it.state === "uploading" ? `${it.pct}%` : it.state === "done" ? "✓" : "✕"}</span>
          </div>
          {it.state === "uploading" && (
            <div className="bar" role="progressbar" aria-valuenow={it.pct} aria-valuemin={0} aria-valuemax={100}>
              <div style={{ width: `${it.pct}%` }} />
            </div>
          )}
          {it.state === "done" && it.result && (
            <div className="note">
              <span className="ok">{it.result.n_chunks} chunks indexed</span>
              {it.result.n_pii_masked > 0 && ` · PII masked in ${it.result.n_pii_masked}`}
              {it.result.n_dropped > 0 && ` · ${it.result.n_dropped} suspicious chunk(s) dropped`}
            </div>
          )}
          {it.state === "error" && <div className="err">{it.error}</div>}
        </div>
      ))}
    </section>
  );
}
