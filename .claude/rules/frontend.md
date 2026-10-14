---
paths:
  - "frontend/web/**"
---

# Client

- The API client is generated from the services' OpenAPI specs. Generated code is never edited by hand — only regenerated.
- The player is hls.js. The JWT is sent with every manifest and segment request via `xhrSetup`.
- The access token is renewed via the refresh token without the user noticing.
- A video in the `uploaded` status is shown as "processing".

More: `.claude/flows/`.
