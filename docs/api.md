# API

- **Contract:** `infra/openapi.yaml`, generated from the server by `python -m scripts.export_openapi`. Do not edit it by hand.
- **Live docs:** `http://localhost:8000/docs` (Swagger) and `/redoc`.
- **Mock for app work:** `npx @stoplight/prism-cli mock infra/openapi.yaml`
- **Auth:** call `POST /auth/otp` then `POST /auth/verify` (dev code `123456`), and send `Authorization: Bearer <access_token>` on every call.
- **Errors:** `{"error": {"code": "...", "message": "..."}}`. Validation errors use FastAPI's 422 shape.
- **Design and request flows:** [server-design.md](server-design.md).
