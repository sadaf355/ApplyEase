# Accessibility testing protocol

Automated checks (axe in Playwright, Lighthouse in CI) catch a minority of accessibility problems. This protocol is how the
rest is found, and where the evidence for the project is recorded. **Nothing below has been run yet: every results table is
empty on purpose.** Fill them in as you test; do not invent entries.

## 1. Automated gates (run on every push)

| Gate | Command | Passes when |
|---|---|---|
| axe on every page | `npm run test:a11y` | no violations at any impact level |
| Lighthouse | `npm run test:lighthouse` | accessibility score of 0.95 or higher on `/` and `/login` (performance and best practices only warn) |
| Journeys | `npm run test:e2e` | all pass |

Lighthouse audits the public pages only. Signed-in pages are covered by the axe run.

## 2. Manual assistive-technology passes

Use a fresh demo account state (`/__test__/reset`, or a new account). Record the browser and screen-reader versions.

| Setup | Browser | Notes |
|---|---|---|
| NVDA (Windows, free) | Firefox and Chrome | Browse mode and focus mode |
| VoiceOver (macOS) | Safari | Quick Nav on and off |
| VoiceOver (iOS) | Safari | Swipe navigation |
| TalkBack (Android) | Chrome | Explore by touch |
| Keyboard only | Any desktop browser | No mouse, no touchpad |
| Voice (Windows Voice Access or macOS Voice Control) | Chrome or Safari | Say what you see on the controls |

### Tasks (same for every setup)

| # | Task | Pass criteria |
|---|---|---|
| T1 | Sign in as the demo candidate | Page title and heading are announced after sign-in; focus is not lost |
| T2 | Search for "data" and open the first result | Result count is announced; each result link makes sense out of context |
| T3 | Read the Job Lens page | Headings give a usable outline; the AI label and source text are reachable |
| T4 | Start the application and answer every question | Each question is announced with its label and hint; progress is clear |
| T5 | Leave one required answer empty and press Next | The error is announced once, in plain words, and focus lands sensibly |
| T6 | Leave, return, and resume | The saved step and answers are restored |
| T7 | Review, confirm and submit | Nothing is submitted before the explicit confirmation; the receipt is announced |
| T8 | Upload a resume on the profile page | Status and errors are announced; the file name appears |
| T9 | Sign out another device on the Settings page | The device list updates and the change is announced |

Also check, once per setup: skip link works; visible focus on **every** control, including those on dark green backgrounds
(the focus ring was only audited for light backgrounds); zoom to 200% and 400% without horizontal scrolling; high contrast
mode; reduced motion removes nonessential movement.

### Results log

| Date | Tester | Setup (versions) | Task | Pass / fail | What happened | Issue # |
|---|---|---|---|---|---|---|
| | | | | | | |

## 3. Sessions with disabled users (aim for 3 to 5)

Work with a local organisation, college accessibility cell or disability group. Pay or thank participants. Get consent, and
tell them they can stop at any time and that you are testing the software, not them.

1. Ask what assistive technology they use and set up their own device if they prefer.
2. Give tasks T2, T4 and T7 as goals ("find a data job and apply"), not as instructions. Do not help unless they ask.
3. Ask them to think aloud. Note where they hesitate, backtrack or give up, and how long each task takes.
4. Afterwards ask the 10 System Usability Scale statements (1 = strongly disagree, 5 = strongly agree) and one open question:
   "What would make you trust this more?"
5. Record only what they agreed to share. Keep names out of the log; use P1, P2, P3.

**SUS score:** for odd-numbered statements subtract 1 from the answer, for even-numbered subtract the answer from 5, add all ten,
multiply by 2.5. Above 68 is average; the target here is 80.

| Participant | Assistive tech | T2 done? | T4 done? | T7 done? | Time to apply | SUS | Key quote |
|---|---|---|---|---|---|---|---|
| P1 | | | | | | | |

## 4. Triage

| Severity | Meaning | Action |
|---|---|---|
| Blocker | The task cannot be completed with this setup | Fix before showing the project |
| Serious | Completed only with great effort, or with outside help | Fix this phase |
| Minor | Confusing or untidy, but completed | Log it; fix if time allows |

For each issue record the setup, the steps, what was expected and what happened, then add a test where one is practical.

## 5. Findings from the static colour audit (already fixed in the code)

- The success message colour on its green background was 4.24:1; it now uses a darker text colour (about 6:1).
- Text input borders were about 1.3:1 against the page; they now use a border colour above 4:1 (black in high contrast).
- Still to check by hand: the focus ring on dark green buttons and panels, and the orange accent where it carries meaning
  (it is 2.3:1 on white, fine for decoration but not for conveying information).
