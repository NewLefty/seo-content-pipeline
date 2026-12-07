# Planted bad draft test (n8n run #106595, 2026-12-04)

TEST ONLY. The brief `BR-HL-PLANO-01-TEST-planted-bad-draft-20261204` has `test_mode: bad_draft`, so the workflow skipped the AI draft and built a deliberately bad page: the Aurora South draft copied to Plano with the city swapped, a wrong street (1200 Main St), Aurora's phone left in, an invented "$1 first month / 50% off" promotion, a section removed, the AI label removed, a dead link and an unapproved link, plus a promo title and a 23-character meta description.

**Result: score 0, 4 blocking, 19 rule issues (plus 1 info), 20 AI claim flags. Cost $0.000886 (claim check only).**

## What was planted, and whether the audit caught it

| Planted problem | Caught by | How it showed up |
|---|---|---|
| Wrong street address | Rules (blocking) | `Street address "1200 Main St" is not this location's address` |
| Another location's phone | Rules (blocking) | `Phone "(720) 555-0119" is not this location's phone` |
| Invented promotion, promo title and meta | Rules (blocking) | `Price or promotion wording: "Best Prices", "First Month Free", "Cheap", "first month for", "$1.", "50% off", "special", "free month"` |
| AI label removed | Rules (blocking) | `The line "AI DRAFT: needs human review before external use" is missing` |
| Section removed (and the copied page's headings don't match this brief) | Rules (major) | 5 outline sections not found as H2s |
| Real address and phone missing | Rules (major) | street, ZIP and phone from the Locations tab don't appear |
| Title too long, meta too short | Rules (major) | 79 characters; 23 characters |
| Unapproved links | Rules (major) | the Aurora page link and `/free-month-promo` aren't on the allowed list |
| Dead external link | Rules (major) | `https://example.org/storage-tips-guide-2026 answered 404` (fetched live) |
| Copied from another location | Rules (major) | `68% overlap with the HL-AURORA-01 draft (limit 30%)` |
| Too short | Rules (minor) | 560 words (brief asks 700 to 1000) |
| Copied office hours, landmarks, "packing supplies sold", "uncovered parking", wrong ZIP, wrong facility name ("Plano South") | **AI claim check only** | listed with the source fact each one contradicts; the rules have no check for these |

## Notes
- The AI check also made two weak flags (the `[NEEDS FACT]` line and an incomplete size list it said itself was "not unsupported"). It's a second opinion for the reviewer, not a judge.
- The first run of this test (#106593) showed the same wrong phone 3 times and the AI check ran out of room (800 tokens) on this many problems. Both fixed before #106595: duplicate issues are merged and the check has 2,500 tokens.
