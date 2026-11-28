import assert from "node:assert/strict";
import { test } from "node:test";
import { parseBlock, parseSSE } from "./sse.ts";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(c) {
      for (const ch of chunks) c.enqueue(enc.encode(ch));
      c.close();
    },
  });
}

async function collect(chunks: string[]) {
  const out = [];
  for await (const e of parseSSE(streamOf(chunks))) out.push(e);
  return out;
}

test("parseBlock reads event name and JSON data", () => {
  assert.deepEqual(parseBlock('event: node\ndata: {"node":"router"}'), {
    event: "node",
    data: { node: "router" },
  });
});

test("parseBlock ignores comments and data-less blocks, keeps non-JSON as text", () => {
  assert.equal(parseBlock(": ping"), null);
  assert.deepEqual(parseBlock("data: hello"), { event: "message", data: "hello" });
});

test("events split across chunks and CRLF are reassembled", async () => {
  const events = await collect([
    'event: thread\r\ndata: {"thread_id":"t1"}\r',
    '\n\r\nevent: node\ndata: {"no',
    'de":"writer"}\n\n',
  ]);
  assert.deepEqual(events, [
    { event: "thread", data: { thread_id: "t1" } },
    { event: "node", data: { node: "writer" } },
  ]);
});

test("multi-byte characters split across chunks decode correctly", async () => {
  const bytes = new TextEncoder().encode('event: answer\ndata: {"answer":"€12"}\n\n');
  const cut = bytes.indexOf(0xe2) + 1; // split inside the euro sign
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      c.enqueue(bytes.slice(0, cut));
      c.enqueue(bytes.slice(cut));
      c.close();
    },
  });
  const out = [];
  for await (const e of parseSSE(stream)) out.push(e);
  assert.deepEqual(out, [{ event: "answer", data: { answer: "€12" } }]);
});
