# Roadmap

The north star: everything a human personal trainer does for you, available at any hour, for a fraction of the cost.

## Week 1 (done): MVP loop
- [x] Onboarding: body stats, goal, diet, **home staples**, equipment, schedule, coach intensity
- [x] Target engine (BMR/TDEE, macros, water, steps) with safety floors
- [x] Food logging by text and photo, editable estimates, clarifying questions
- [x] Post-meal coach feedback (protein/carb/fat verdicts + next move)
- [x] Over-budget recovery plan (spread over 2 days, capped, plus steps)
- [x] Proactive nudge engine (11 rules, once per day each, time-windowed, one per tick)
- [x] Coach chat with memory of durable facts ("trains at 6am")
- [x] Meal ideas from home foods that fit the remaining budget; asks first if it doesn't know your food
- [x] Workout plan (full body / upper-lower / PPL by days and equipment), form cues, set logging, rest timer
- [x] Progressive overload suggestions + volume PRs
- [x] Daily weigh-ins, weekly-average trend, weekly check-in with photos and auto target adjustment
- [x] Water + steps (iOS pedometer sync)
- [x] All-ages coaching: kid / teen / adult / senior bands with different targets, nudges, plans and guardrails
- [x] Offline mock mode, 23 backend tests, typed mobile app

## Week 2 (done): fixes from my own first test run
- [x] Offline food table grew by 28 dishes (mutton curry, keema, kidney, liver, egg/fish/paneer curries,
      pulao, kadhi, lassi, sweets, plus common US foods)
- [x] Unknown dishes get a low-confidence category guess ("curry", "noodles", "dessert"...) instead of nothing
- [x] Portion words ("small bowl", "large plate") scale estimates; "chicken ... gravy" counts as a curry, not grilled chicken
- [x] Meal ideas stay inside the remaining budget even after a protein top-up; no half eggs
- [x] "Rebuild plan" rotates to different exercises and always says what changed (or why nothing could)
- [x] Offline coach chat answers its own quick prompts (bad day, cravings, meal prep, water, protein)
- [x] 12 new tests (35 total)
- [ ] Add an Anthropic API key and re-test with real AI (needs my key)

## Week 3 (done): ready for the cloud
- [x] Postgres support (works with the `DATABASE_URL` that Render / Railway / Neon / Supabase hand out)
- [x] Same test suite runs against real Postgres in CI, plus a Docker build check
- [x] Dockerfile + Render blueprint; `/health` checks the database
- [x] Nudges can be driven by an external cron (`/internal/run-nudges` + GitHub Actions) so they fire on free hosts that sleep
- [x] Deploy guide in `docs/DEPLOY.md`
- [x] Create the Neon + Render accounts and do the first deploy (done in week 6)

## Week 4 (done): real accounts
- [x] Email + password sign up and log in (scrypt password hashing, signed 30-day tokens)
- [x] Every endpoint requires a valid token; the old `X-User-Id` header no longer works
- [x] Login throttling (5 failed tries per email per 15 min) and no account probing
- [x] App: account step in onboarding, log in screen, log out, auto return to log in when a session expires
- [x] Existing databases get the new columns automatically on startup
- [x] 8 new tests (47 total), checked on SQLite and Postgres

## Week 5 (done): safe to deploy
- [x] Progress photos are saved in the database instead of the server's disk, so a redeploy can't wipe them
      (older photos on disk still load)
- [x] Photo uploads only accept images, max 5 MB
- [x] With `SPOTTER_ENV=production` the server refuses to start without a strong login secret, the cron secret, and Postgres
- [x] 12 new tests (59 total), checked on SQLite and Postgres, plus an upgrade test from a Week 4 database
- [x] Create the Neon + Render accounts and do the first deploy (done in week 6)

## Week 6 (done): first real deploy
- [x] Neon Postgres + Render API, both in US East 2 (Ohio); live at `spotter-api-tw3e.onrender.com`
- [x] Production startup checks passed on the first deploy; `/health` reports Postgres
- [x] Fixed tests that broke when daylight saving time ended

## Weeks 7-8 (done): reminders that fire on time
- [x] Measured GitHub's `schedule:`: set to every 30 min, it ran about every 6 hours on this quiet repo
- [x] Tried cron-job.org calling the API directly: on time, but its requests never wake a sleeping free Render server
- [x] Final setup: cron-job.org calls GitHub's "run workflow" API every 30 min (6:00 to 23:30 New York time),
      and the GitHub runner wakes the server and runs the nudge pass; tested end to end against a sleeping server
- [x] Workflow can't overlap itself and retries longer while the server wakes

## Week 9 (done): delete account
- [x] Settings > Delete account: asks for your password, then erases the account and every row tied to it
      (meals, logs, chats, notifications, check-ins, workouts, progress photos), in one transaction
- [x] Wrong password returns 403 (not 401, which would sign you out) and deletes nothing
- [x] A test fails if a new table with a user_id is ever added without being included in the delete
- [x] 7 new tests (66 total), checked on SQLite and Postgres, plus a browser test of the whole flow

## Week 10 (done): login lockout that survives sleeps
- [x] Failed logins are stored in a `loginattempt` table instead of server memory, so the 5-tries-per-15-minutes
      lock survives restarts and the free server's sleeps (it was resetting many times a day)
- [x] Stores a SHA-256 hash of the email, never the address itself; expired rows are cleaned up on each failure
- [x] Deleting an account also clears its failed-login rows, in the same transaction
- [x] 8 new tests (74 total), checked on SQLite and Postgres

## Week 11 (done): logins don't leak which emails exist
- [x] A login for an email with no account now runs the same slow password check (against a dummy hash) as a
      wrong password for a real account. Measured: before, 8 ms vs 49 ms; after, about 50 ms for both
- [x] 6 new tests (80 total) count the password-hash runs on every failure path

## Week 12 (done): change password
- [x] Settings has a "Change password" card: current password + new one (at least 8 characters)
- [x] Changing it signs out every other device. Each token now carries a version number that must
      match the user's; changing the password bumps it. The phone that made the change gets a fresh token
- [x] Wrong current password returns 403 (not 401, which would log the app out) and counts toward the
      same 5-tries lockout as login, so a stolen session can't be used to guess the password
- [x] Old tokens (no version in them) count as version 0, so the deploy logs nobody out
- [x] 9 new tests (89 total)

## Week 13 (done): log out of all devices
- [x] Settings has a "Log out of all devices" button (email accounts). It bumps the user's token version,
      so every token issued so far stops working, this phone's included
- [x] 4 new tests (93 total)

## Next (weeks 14+)
- [ ] Run it on my own phone for a week with a real API key and fix whatever annoys me
- [ ] Password reset by email (needs an email service), and Sign in with Apple / Google
- [ ] Better food data: USDA FoodData Central + Open Food Facts barcode scan
- [ ] "Plan my day" mode: coach proposes breakfast/lunch/dinner in the morning, evening check-in compares plan vs actual
- [ ] Weekly meal-prep plan + grocery list from home foods
- [ ] Coach memory review screen (see/edit what the coach has learned)
- [ ] Apple Health / Google Health Connect for steps, workouts, weight
- [ ] Kids: real verifiable parental consent (COPPA), parent dashboard, parent-approved reminders,
      kid-friendly visuals (badges, streak pets), bigger tap targets
- [ ] Seniors: large-text mode, simpler navigation, caregiver sharing, chair-based routines
- [ ] Have a pediatric dietitian / physio review the youth and senior rules

## Stretch goals
- [ ] **Voice check-in calls.** The weekly check-in as a real conversation: the coach calls (or you tap "call coach"),
      asks the check-in questions out loud, reacts to answers, and writes the same structured review.
      Build on the existing check-in API: speech-to-text in, coach turn, text-to-speech out
      (realtime voice API or Whisper + TTS). Daily 2-minute "how did today go" calls after that.
- [ ] **Camera form check**: on-device pose estimation (MediaPipe / MoveNet) for squat depth, knee cave,
      bar path, rep counting. Builds on the PosePal hackathon work.
- [ ] Progress photo comparisons (side-by-side, same pose, alignment)
- [ ] Web app (the Expo app already exports to web; needs a desktop layout)
- [ ] Group / buddy accountability
- [ ] Payments and a human-coach escalation tier

## Open questions
- How pushy is too pushy? Need real users to tune nudge frequency per coach tone.
- Photo calorie estimates are the weakest link (hidden oils). Is "photo + one-line note" enough, or do we need portion references?
- Liability: what's the right line between coaching and medical advice for people with conditions?
