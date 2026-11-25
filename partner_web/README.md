# Kaabil Partner Portal

> **Status: old, kept for reference.** This portal was built for the first proof of concept (SQL backend, older module names). It does not talk to the current `server/`. A new partner and CSR impact view is planned in [docs/ROADMAP.md](../docs/ROADMAP.md).

The Flutter web app for **panchayats, NGOs, employers and district admins**. Students and teachers use the Kaabil phone app instead.

## One portal, four experiences

Each account type gets its own menu, wording, colour and dashboard. They're built from the capabilities the server returns, and the server enforces the same capabilities.

| Account | Menu (in order) | Dashboard focus |
|---|---|---|
| **Gram Panchayat** (green) | Village tasks, Scheme help, Verify credential, Catalog, Suggest a fix | 5 ready-made village tasks, youth paid, scheme deadlines to announce at the gram sabha |
| **NGO** (purple) | Outreach camp, Gaon Missions, Internships & openings, Catalog, Suggest a fix, Verify | Today's camp tally (students screened, schemes found, ₹ unlocked), schemes closing soon |
| **Employer** (orange) | Openings, Talent pool, Verify candidate, Catalog, Suggest a fix | Hiring funnel, verified skills nearby (counts only; under 3 hidden) |
| **District admin** | Everything, plus the review queue and admin tools | District overview and pending reviews |

Partner accounts are created by an admin (Admin tools, then Create an account), who picks Panchayat, NGO or Employer.

## What it does

| Area | For | What you can do |
|---|---|---|
| Dashboard | everyone | Missions, attempts, pay and openings at a glance. Admins also get district stats and the number of pending reviews. |
| Gaon Missions | partners | Post paid local tasks (steps, pay, skill) with a live student preview, and track attempts and approvals. |
| Openings | partners | Post apprenticeships, internships and jobs. Set "who can apply" in plain language with the rule builder, and see applications. |
| Scheme checker | partners | Check a student's scholarship eligibility during outreach. You get reasons, the one question to ask for a "maybe", documents and official links. |
| Verify credential | anyone | Paste a student's QR link or credential to check the Ed25519 signature. Also public, with no sign-in, at `#/check`. |
| Catalog | everyone | The careers, schemes and published lessons that students see. |
| Suggest a fix | partners | Propose corrections to schemes, careers, courses, exams and skills. An admin reviews each one before students see it. |
| Review queue | admins | Approve or reject suggested data changes. |
| Admin tools | admins | Create partner, teacher and admin accounts, add schools, and send SMS deadline reminders. |

**Privacy:** the portal never shows student names, phones or photos; attempts and applicants appear as `Student •a1b2`. It never creates accounts: sign-in is login-only, and an admin creates partner accounts.

## Run it

```bash
# 1. API with demo data (from server/)
python -m scripts.demo_reset --beat 10
uvicorn app.main:app --port 8000

# 2. Portal (from partner_web/)
flutter run -d chrome --dart-define=KAABIL_API=http://localhost:8000
```

Demo sign-in, with OTP `123456`:

| Account | Phone |
|---|---|
| Gram Panchayat Velhe (panchayat) | `+919000200001` |
| Pune Skills NGO (NGO) | `+919000200002` |
| Bharat Textiles (employer) | `+919000200003` |
| District Admin | `+919000090001` |

You can change the API address on the login page, under "Server".

**Deploy** as a static site:

```bash
flutter build web --dart-define=KAABIL_API=https://<api-host>
```

Serve `build/web`. It uses hash URLs, so any static host works.

## Code map

- `lib/app/`: session, which keeps the token in browser storage; the router (auth redirects, admin-only routes); and the theme.
- `lib/ui/`: the responsive shell, the shared widgets, and the rule builder.
- `lib/pages/`: one file per area.
- API calls and models come from `packages/kaabil_core` (`KaabilApi`).
