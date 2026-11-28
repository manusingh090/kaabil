# Demo script

From the Round 2 deck (slide 7). The demo student is **Rahul**: B.Com year 2 by distance learning, 85th percentile in Class 12, family income ₹3 lakh. Setup and login are in the [README](../README.md#run-it-locally) (any phone, code `1234`).

1. **Pick a language:** मराठी, हिंदी or English on the login screen. It can be switched later from Home.
2. **Know me:** say your name, age, what and where you study, then answer up to 5 questions about daily life by voice (or type). Kaabil reads the profile back. On Yes, it saves the profile and the Kaabil Card, which waits for the teacher check.
3. **Plan my path:** Kaabil asks only what it still needs, reads it back, then shows every career that fits, with time, cost and pay as ranges with sources, and first steps. It takes about 20 seconds.
4. **Find money:** consent for private details, then one short question per turn with tap answers. Each scheme is checked rule by rule with the official clause. The Central Sector Scholarship is vetoed by the "regular course only" rule, so Rahul sees "not eligible" with the clause, then the schemes he does qualify for.
5. **Mentor:** log in as Meena (demo login, `python -m scripts.seed_demo`). Her home shows My students (Priya, Rohit, Sakshi, Amol and Neha, each with where they stand), Missions to sign (Rohit's photo), Jobs (organisations' openings and local WhatsApp jobs; tap Refer a mentee) and My modules (two modules, one sold to Priya, earnings shown; payment simulated). The Kaabil Card needs no check: it is shareable as soon as the student says yes.
6. **Village Missions:** the student opens Village Missions, takes on "Check the village water tank" (₹100 from a CSR partner: ₹70 to the student, ₹10 to the mentor, ₹20 to Kaabil) and sends the photo (the student must be in a mentor's group). The mentor sees it under "Missions to sign" with the Proof Checker's advice (shows the task? taken after accepting? location? reused?) and approves. The Kaabil Card now shows a Proof of Skill: Field survey. Seed first: `uv run --env-file .env python -m scripts.seed_missions`.

Coming next (see [ROADMAP.md](ROADMAP.md)):
- **Go offline:** the message is queued on the phone, then sent and answered on reconnect. Today a failed send keeps the answer and retries with the same message id; the full outbox is P0.
