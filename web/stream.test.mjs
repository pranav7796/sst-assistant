import {test} from "node:test";
import assert from "node:assert/strict";
import {readEvents} from "./app/readEvents.js";

test("Decode split UTF-8 characters and multiple SSE frames", async () => {
  const events = [];
  const data = new TextEncoder().encode(
    'event: progress\ndata: "Loading…"\n\nevent: excerpt\ndata: {"text":"CGR ≥ 5.5"}\n\nevent: done\ndata: {"answer":"CGR ≥ 5.5"}\n\n'
  );
  const stream = new ReadableStream({start(controller) {
    for (const byte of data) controller.enqueue(Uint8Array.of(byte));
    controller.close();
  }});
  const result = await readEvents(new Response(stream), item => events.push(item));
  assert.equal(result.answer,"CGR ≥ 5.5");
  assert.equal(events[1].partial.answer,"CGR ≥ 5.5");
});

test("Reject an interrupted stream", async () => {
  await assert.rejects(readEvents(new Response('event: done\ndata: {'),()=>{}),/Interrupted/);
});
