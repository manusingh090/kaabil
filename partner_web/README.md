# Kaabil Partner Portal

The Flutter web app for **panchayats, NGOs, employers and district admins**. Students and teachers use the Kaabil phone app instead.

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
| Gram Panchayat Velhe | `+919000200001` |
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
