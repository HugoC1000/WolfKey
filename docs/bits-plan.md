# WolfKey Bits Plan

**Target release:** December 1, 2026  
**Goal:** Add a simple points system called bits, a small name-color shop, profile display, and a leaderboard.

## First release scope

- Keep the existing `UserProfile.points` database field as the bits balance; label it “bits” in the interface.
- Award bits from the backend after valid posts, solutions, and comments are successfully created.
- Award capped engagement bonuses for distinct upvotes, meaningful replies, and qualified views.
- Add a shop with a small allowlisted palette of name colors.
- Show a user’s balance and active name color on their profile.
- Add an all-time leaderboard, initially showing the top 20 users.
- Use one shared service for awards so web and mobile actions follow the same rules.

## Suggested bits formula

Bits are awarded to the person who contributed the content. A post’s author can also earn capped bonuses when other users engage with that post.

| Event | Bits | Limit |
|---|---:|---|
| Publish a valid post | +2 | Once per post |
| Submit a valid solution | +3 | Once per solution |
| Write a valid comment or reply | +1 | Once per comment |
| Receive an upvote on a post | +1 | Up to 8 per post |
| Receive a meaningful reply to a post | +1 | Up to 5 per post |
| Reach 10 unique, signed-in readers of a post | +1 | Up to 2 per post |
| Have a solution accepted | +5 | Once per solution |

**Maximum from one post:** 22 bits (2 for posting, 8 from upvotes, 5 from replies, and 2 from views). An accepted solution can earn its own contribution award and acceptance bonus.

### Counting rules

- Count each user’s upvote and qualified view on a post once. Exclude the post author’s own activity.
- Count a reply bonus only for a valid reply written by another user. The person writing a comment or reply can still earn the +1 contribution award.
- Count views only from signed-in users; raw page loads and repeat views do not count.
- Do not award bits for downvotes, votes cast, edits, or the author’s own activity.
- Make each award one-time and safe against duplicate requests. Reverse the related award if the content is deleted or removed by moderation.
- Keep these rates and caps in one backend location so they can be adjusted without searching through view and API code.

## Basic shop and display

- Start with a small set of preset colors and fixed prices (suggested range: 10–25 bits).
- Only accept colors from the server’s allowlist; do not accept arbitrary CSS values.
- Show the balance and price before purchase, and reject purchases that exceed the available balance.
- Decide before implementation whether purchase permanently unlocks a color or changes the active color each time. Permanent unlocks are friendlier but require storing which colors a user owns.
- Display the balance and selected color on web and mobile profiles. Ensure the leaderboard uses the same balance as the profile.

## Timeline

| Dates | Work | Deliverable |
|---|---|---|
| Nov 17–18 | Confirm the formula, color prices, ownership rule, and whether accepted-solution bonus is in v1. Map web/mobile profile and leaderboard entry points. | Agreed feature spec |
| Nov 19–21 | Add shared earning logic to post, solution, and comment creation. Cover one-time awards and deletion/moderation reversals. | Backend awards work consistently |
| Nov 22–24 | Add color catalog, purchase flow, active-color field, and balance checks. | Users can buy and equip a color |
| Nov 25–27 | Add profile balance/color display and all-time leaderboard to web and mobile. | Feature screens use backend data |
| Nov 28–29 | Check retries, low balances, deleted content, inactive accounts, and empty leaderboard. Fix release blockers. | Release candidate |
| Nov 30 | Feature freeze; deploy to staging and walk through earning, shop, profile, and leaderboard. Prepare rollback notes. | Push-ready build |
| Dec 1 | Release and confirm the feature works on web and mobile. | Bits launch |

## Later options

Consider weekly or monthly leaderboards, achievement badges, bits history, and moderation balance adjustments after the first release. Add daily earning limits only if real use shows they are needed.
