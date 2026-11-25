---
paths:
  - "src/api/**"
  - "tools/**"
  - "tests/api/**"
---

# The API client

- Every service writes its OpenAPI document to `backend/<service>/openapi.json` (`mise run openapi` in the service; a test of the service fails when the file is out of date). `mise run generate` turns it into `src/api/<service>/schema.d.ts`, and `src/api/<service>/client.ts` is the only code that knows the address and the types of that service (`openapi-fetch`).
- **Never edit `schema.d.ts`.** After a change of an API: `mise run openapi` in the service, then `mise run generate` here, then the TypeScript compiler lists every place that must follow. `mise run check` fails when the generated types are out of date, and the workflow runs when an `openapi.json` changes.
- The generator is a project of its own, `tools/openapi/` (its own `package.json` and lock file): `openapi-typescript` needs the JavaScript API of TypeScript 5, which TypeScript 7, the compiler of the client, does not have. Move it back to the client when the generator supports TypeScript 7.
- The clients keep cookies only for auth (`credentials: "include"`, decision 0034). The client of another service (`src/api/video-uploading/client.ts`) sends the `Authorization` header and no cookie, and uses the session middleware (renews the token on a 401 and repeats the request). `tools/generate.sh` knows the services by the pair `backend folder:client folder` (`video_uploading:video-uploading`, `video_catalog:video-catalog`); add a pair for a new service.
- `src/api/auth/account-client.ts` is the client of auth for what a signed-in user does with their own account (`/account/*`): the same client as `client.ts` plus the session middleware (the token, and the renewal on a 401). It is a file of its own because the middleware imports the session, which imports `client.ts`.
- `src/api/video-catalog/client.ts` has two clients of one service: `videoCatalogClient` is public (no token, no cookie: the feed and the page of a video), and `accountVideoCatalogClient` uses the session middleware, for "my videos" (`/me/videos`), which needs the token. `src/api/video-streaming/` is the Rust service, which has no OpenAPI file: the path `/files/{bucket}/{key}` is typed by hand in `client.ts`, it uses the session middleware, and `files.ts` fetches a file as a `Blob`. The bucket and the key are what the catalog gives (`preview`, later `playback`).
