# 0041. Real-time notifications: server-sent events, a token in the header, and a table between two processes

**Status:** accepted · **Date:** 2026-11-25

## Context

An open tab of the client must hear that a video is ready or failed without a reload (E8-S4, E10-S7). The backlog leaves the choice of WebSocket or SSE to the implementation. Two things shape it: the token (the service must verify the user, and `EventSource` of the browser cannot send an `Authorization` header), and the processes: the events are read by the container `notification-consumer`, while the browser is served by the HTTP container, a different process.

## Options

- **WebSocket.** Two ways, which the notifications do not need (the page says nothing to the server); the browser does not reconnect by itself; the token goes in the address or in the first message.
- **SSE with `EventSource`.** The simplest in the browser and reconnects by itself, but sends no header: the token would go in the query string, where logs, proxies, and the history keep it.
- **SSE read with `fetch`.** The same protocol, the token in the `Authorization` header like every other request; the page reads the stream itself (a parser of a few lines) and reconnects itself, with the id of the last event it saw.
- **How the two processes meet:** the consumer publishes to the HTTP process (Redis, Postgres `LISTEN/NOTIFY`, an internal call), or the consumer writes a table and the HTTP process reads it, or both run in one process.

## Decision

- **Server-sent events read with `fetch`.** `GET /notifications/stream` on `notification` needs the access token (the same JWKS check as the other services; 401 for a missing or bad token, 503 when the keys of `auth` cannot be had). The page reads the response as a stream and parses the events; when the connection drops it connects again with `Last-Event-ID`.
- **A table between the two processes.** The consumer adds an entry to `notifications` (an inbox, with an increasing number) when it learns the result of a video; the stream reads the table for the entries of the user after the last number it sent (a look every second, each look its own short transaction, nothing is held between looks). The number is the id of the event, so `Last-Event-ID` is enough to resume, and nothing a user missed while the page was closed is lost for the next connection. A stream that has no `Last-Event-ID` starts from now: a page that is opened is not flooded with what happened before.
- **The inbox is separate from the email.** Two results are remembered for each video (`emailed`, `announced`) and told in two transactions, so a mail server that is down, or an author whose address is not known, does not hold back the entry in the application.
- **Beats.** The stream sends a comment line (`: beat`) when it opens and after every 15 quiet seconds, so the connection is not closed as idle.

## Consequences

- A look every second per open tab is simple and costs a query each. `LISTEN/NOTIFY` would wake the stream when an entry is added (idea I-45); a single process would need no table, but would tie the reading of events to the serving of pages.
- The inbox grows; old entries are never deleted yet (a cleanup is part of the same idea).
- The client reads the stream with its own code (no library), and has to take care of reconnecting and of the renewal of the token (401).
