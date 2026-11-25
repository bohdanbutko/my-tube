import { describe, expect, it } from "vitest";

import { createParser } from "@/features/notifications/sse";

const parse = (...chunks: string[]) => {
  const parser = createParser();
  return chunks.flatMap((chunk) => parser.push(chunk));
};

describe("the parser of server-sent events", () => {
  it("gives the id, the type, and the data of an event", () => {
    expect(parse('id: 7\nevent: notification\ndata: {"a":1}\n\n')).toEqual([
      { id: "7", event: "notification", data: '{"a":1}' },
    ]);
  });

  it("gives an event that comes in pieces, even cut in the middle of a line, when it is whole", () => {
    expect(parse("id: 7\neve", "nt: notification\nda", "ta: x\n", "\n")).toEqual([
      { id: "7", event: "notification", data: "x" },
    ]);
  });

  it("gives several events of one chunk, and takes the lines of CRLF too", () => {
    expect(parse("id: 1\r\ndata: a\r\n\r\nid: 2\r\ndata: b\r\n\r\n")).toEqual([
      { id: "1", event: "message", data: "a" },
      { id: "2", event: "message", data: "b" },
    ]);
  });

  it("ignores the beats (comment lines) and what has no data", () => {
    expect(parse(": beat\n\n: beat\n\nid: 3\n\n")).toEqual([]);
  });

  it("joins the lines of data with a newline", () => {
    expect(parse("data: one\ndata: two\n\n")).toEqual([
      { id: undefined, event: "message", data: "one\ntwo" },
    ]);
  });
});
