export interface SseEvent {
  id: string | undefined;
  event: string;
  data: string;
}

/**
 * A parser of server-sent events: it is given the text as it arrives, in any pieces, and gives the events that became
 * whole. A comment line (the beat) and an event with no data are dropped, as the standard says.
 */
export function createParser() {
  let rest = "";
  let id: string | undefined;
  let event = "message";
  let data: string[] = [];

  function line(text: string, events: SseEvent[]) {
    if (text === "") {
      if (data.length > 0) events.push({ id, event, data: data.join("\n") });
      id = undefined;
      event = "message";
      data = [];
    } else if (!text.startsWith(":")) {
      const colon = text.indexOf(":");
      const field = colon < 0 ? text : text.slice(0, colon);
      const value = colon < 0 ? "" : text.slice(colon + 1).replace(/^ /, "");
      if (field === "id") id = value;
      else if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
  }

  return {
    push(chunk: string): SseEvent[] {
      const events: SseEvent[] = [];
      const lines = (rest + chunk).split(/\r\n|\n/);
      rest = lines.pop() ?? ""; // the last piece has no end of line yet
      for (const text of lines) line(text, events);
      return events;
    },
  };
}
