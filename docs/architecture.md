# Architecture

Source of truth: Kaabil_PoC_Plan_v2.pdf, section 3.

- Student/teacher app: Flutter Android. Core logic lives in `packages/kaabil_core`; Android-only code lives in `app/lib/platform`.
- Backend: FastAPI on Supabase (Postgres 16 + pgvector, phone OTP, Storage).
- Offline: an outbox table syncs directly to the cloud, or through the teacher phone hub (shelf + nsd) over hotspot.
- Partner portal: Flutter web on `kaabil_core`. District dashboard: Metabase.
