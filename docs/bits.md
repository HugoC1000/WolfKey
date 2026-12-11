# Bits

Bits are WolfKey's points. Users earn them for contributing and spend them on
name colors. The balance is the existing `UserProfile.points` field.

All rates, caps, shop colors and prices live at the top of
`forum/services/bits_services.py`. The earning rules are listed on `/bits/` and
returned by `GET /api/bits/`, so clients never hard-code them.

## Earning rules

| Action | Bits | Limits and conditions |
|---|---:|---|
| Publish a post | 1 | One award per post. |
| Submit a solution | 0 | No immediate award. |
| Solution votes | +1 per upvote, −1 per downvote | Net vote adjustment is capped at −3 to +3 per solution; the author's own votes do not count. |
| Write a comment | 1 | One award per comment. |
| Post receives an upvote | 1 | Up to 3 per post, from other users. |
| Post reaches unique readers | 1 | One per 10 unique signed-in readers, up to 2 per post. The author does not count. |
| Solution is accepted | 1 | The solution author must be someone other than the post author. |

Awards can be reversed when related content is removed or the accepted solution
changes. Existing award amounts are retained, including when a reversed award
is restored. The accepted-solution rate of 1 applies to newly created awards.
Only votes cast or changed after this rule is deployed count toward solution vote adjustments. Existing votes do not affect balances unless the voter changes their vote.

## Mobile integration

All endpoints use token auth (`Authorization: Token <key>`), the same as the
rest of the app API. Errors are `{"error": "<message for the user>"}` with the
HTTP status shown.

### Profile

`GET /api/profile/` and `GET /api/profiles/<username>/` now include:

| Field | Type | Notes |
|---|---|---|
| `userprofile.points` | int | Bits balance. Label it "Bits". Can be negative after content is deleted. |
| `userprofile.name_color` | string or null | Hex such as `"#DC2626"`; null means the default text color. Apply it to the display name. |

### Shop: `GET /api/bits/`

```json
{
  "balance": 33,
  "active_color": "ocean",
  "colors": [
    {"key": "crimson", "label": "Crimson", "hex": "#DC2626", "price": 25,
     "owned": false, "active": false, "affordable": true}
  ],
  "earning_rules": [
    {"reason": "post", "label": "Published a post", "bits": 1, "cap_per_post": null},
    {"reason": "post_upvote", "label": "Post received an upvote", "bits": 1, "cap_per_post": 3}
  ]
}
```

`active_color` is a color key (not hex) or null. Show a buy button for colors
that aren't `owned`, disabled unless `affordable`; show equip for owned ones.

### Buy: `POST /api/bits/colors/<key>/purchase/`

No body. Buying unlocks the color permanently and equips it.

- `200` `{"balance": 8, "active_color": "crimson", "message": "Crimson unlocked"}`
- `400` not enough bits · `403` inactive account · `404` unknown color · `409` already owned

### Equip: `POST /api/bits/colors/equip/`

Body `{"color": "<key>"}`, or `{"color": ""}` to go back to the default.

- `200` `{"active_color": "crimson", "message": "Name color updated"}` (`active_color` is null for the default)
- `403` color not owned · `404` unknown color

### Leaderboard: `GET /api/bits/leaderboard/`

Top 20 active users with a positive balance, all time. Empty list when nobody
has bits yet.

```json
{
  "leaderboard": [
    {"rank": 1, "bits": 42, "name_color": "#059669",
     "user": {"id": 7, "username": "jane-doe-1", "full_name": "Jane Doe",
              "profile_picture_url": "https://..."}}
  ]
}
```

### Earning needs no mobile work

Awards happen on the server when posts, polls, solutions and comments are
created, posts are liked, solutions are accepted, and posts are opened
(`GET /api/posts/<id>/` counts the reader). After an action, refresh the
profile to show the new balance.

## Rollback

The `release` phase in `Procfile` runs `migrate`, so deploying applies
`0078_bits`. That migration only adds a `name_color` column to
`forum_userprofile` and three new tables (`forum_bitsaward`,
`forum_postview`, `forum_namecolorunlock`); it changes no existing data.

**Code only (keeps data, simplest):** redeploy the previous release
(`heroku releases:rollback`). The extra column and tables are ignored by the
old code, and redeploying Bits later picks up where it left off.

**Remove bits completely:**

1. Optionally undo balance changes while the ledger still exists. This leaves
   `points` as it was before launch:

   ```python
   # python manage.py shell
   from django.db.models import Sum
   from forum.models import BitsAward, NameColorUnlock, UserProfile
   for profile in UserProfile.objects.all():
       earned = BitsAward.objects.filter(user=profile.user, reversed_at__isnull=True).aggregate(s=Sum('amount'))['s'] or 0
       spent = NameColorUnlock.objects.filter(user=profile.user).aggregate(s=Sum('price_paid'))['s'] or 0
       if earned or spent:
           UserProfile.objects.filter(pk=profile.pk).update(points=profile.points - earned + spent)
   ```

2. With the Bits code still deployed, run
   `python manage.py migrate forum 0077`. This drops the column and the three
   tables; awards, unlocks and equipped colors are lost.
3. Deploy the commit before Bits. Do this after step 2: migration `0078` is
   missing from older code, so it can't be reversed from there.
