"use client";

import { useRef, useState } from "react";
import { uploadDocument, type IngestResult } from "@/lib/api";
import { Icon } from "./icons";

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
    <section aria-labelledby="lib-h">
      <h2 id="lib-h">Library</h2>
      <button
        type="button"
        className={`drop${over ? " over" : ""}`}
        onClick={() => input.current?.click()}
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
        <Icon name="upload" size={20} />
        <strong>Add documents</strong>
        <span>Drop PDF, DOCX or CSV here, or browse</span>
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        aria-label="Upload documents"
        onChange={(e) => {
          onFiles(e.target.files);
          e.target.value = "";
        }}
      />
      {items.length > 0 && (
        <ul className="docs">
          {items.map((it) => {
            const isCsv = it.name.toLowerCase().endsWith(".csv");
            return (
              <li key={it.id} className={`doc ${it.state === "done" ? "ok" : it.state === "error" ? "err" : ""}`}>
                <span className="ico">
                  <Icon name={isCsv ? "table" : "file"} size={18} />
                </span>
                <span className="nm" title={it.name}>
                  {it.name}
                </span>
                <span className="state">
                  {it.state === "uploading" && (it.pct >= 90 ? "Indexing" : `${it.pct}%`)}
                  {it.state === "done" && <Icon name="check" size={16} />}
                  {it.state === "error" && <Icon name="alert" size={16} />}
                </span>
                {it.state === "uploading" && it.pct >= 90 && (
                  <span className="sub">
                    Parsing and indexing. The first PDF also downloads parsing models, which can take a
                    few minutes.
                  </span>
                )}
                {it.state === "uploading" && (
                  <span
                    className="pbar"
                    role="progressbar"
                    aria-label={`Uploading ${it.name}`}
                    aria-valuenow={it.pct}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <i style={{ width: `${it.pct}%` }} />
                  </span>
                )}
                {it.state === "done" && it.result && (
                  <span className="sub">
                    {it.result.duplicate
                      ? `Already indexed (${it.result.n_chunks} passages), nothing re-processed`
                      : `${it.result.n_chunks} ${it.result.n_chunks === 1 ? "passage" : "passages"} indexed`}
                    {it.result.n_pii_masked > 0 && (
                      <>
                        <br />
                        <span className="flag">
                          <Icon name="shield" size={13} /> PII masked in {it.result.n_pii_masked}
                        </span>
                      </>
                    )}
                    {it.result.n_dropped > 0 && (
                      <>
                        <br />
                        {it.result.n_dropped} suspicious passage(s) dropped
                      </>
                    )}
                  </span>
                )}
                {it.state === "error" && <span className="sub err-msg">{it.error}</span>}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
