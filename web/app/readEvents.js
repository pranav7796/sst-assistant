export async function readEvents(response, update) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const sources = [];
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) throw new Error("Interrupted stream");
      buffer += value;
      let end;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const [event, data] = buffer.slice(0,end).split("\n");
        buffer = buffer.slice(end+2);
        const payload = JSON.parse(data.slice(6));
        if (event === "event: done") return payload;
        if (event === "event: error") throw new Error(payload);
        if (event === "event: progress") update({progress: payload});
        if (event === "event: excerpt") {
          sources.push(payload);
          update({partial:{answer:sources.map(s=>s.text).join("\n"),sources:[...sources]}});
        }
      }
    }
  } finally {
    await reader.cancel();
  }
}
