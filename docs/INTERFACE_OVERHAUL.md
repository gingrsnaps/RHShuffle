# Uniform interface — 2026.12.01-uniform-interface

## Shared presentation

The two screenshots showed a smaller Shuffle clock, a smaller Shuffle pool, an extra EmpireDrop introduction, a full-width success banner, and different leaderboard spacing. The updated pages use the same components and hierarchy:

1. RedHunllef Wager Race heading and provider links.
2. Four countdown units with explicit seconds, published dates, and a large USD pool.
3. The same provider switcher and task toolbar.
4. A compact status row and separate warning space when needed.
5. Matching top-three cards and four-column standings.
6. Refresh information and expandable race details.

Shuffle continues to say weighted wager; EmpireDrop continues to say wager total. The providers keep their real capacities, schedules, reward mappings, links and connection states. A matching appearance does not merge their data.

`templates/public_components.html` supplies the countdown and podium markup. `static/race-clock.js` supplies one countdown calculation/rendering path. `static/design-system.css` defines shared colors, spacing, typography and controls. The public, history and admin styles apply their own layouts using those shared values.

## Admin tasks

| Section | Main task |
|---|---|
| Overview | Compare published dates, pools, participants and connection results |
| Shuffle status | Inspect the source, last response and actual available error details |
| EmpireDrop | Edit dates and rewards, validate/publish, search players and copy IDs |
| Shuffle setup | Prepare the current/next Tuesday week and edit fifteen prizes |
| Shuffle players | Search standings and manage existing wager adjustments |
| Settings | Manage existing access, diagnostics, recovery and saved configuration |

Each page has links to its main sections. Links into disclosures open the relevant section. Forms use 16px input text; labels and help use readable 14px text. The EmpireDrop desktop editor sits beside published information, and narrow screens use one column.

EmpireDrop search filters the already published rows by full provider name or user ID. It does not fetch another provider response, alter rankings, change the draft, or change identity values. Clearing it restores the rows. Copy ID still copies the exact provider `user.hash_id`, not the masked public name.

## Dates and rewards

The current EmpireDrop source remains `2000-code-red-leaderboard-7582tql1zt`, November 30, 2026 at 3 PM Eastern through December 30 at 7 PM Eastern. Its announced pool remains $2,000 USD. Individual rewards use the existing ten-place editor; they are not guessed or copied from another race. Existing configured amounts remain saved.

Use **Validate draft** after editing dates, source, pool or rewards, then **Publish verified race**. A changed race or period clears carried-over draft prize terms. **Load published settings** restores the saved draft values. The current Red preset and monthly template remain explicit draft actions.

Shuffle remains Tuesday 6 PM Eastern through the following Tuesday 6 PM Eastern. **Prepare next race** and **Use current Tuesday week** change the form draft. The review/save workflow remains in place.

## Performance

Both public clocks subscribe to the same one-second tick. No provider-tab switch creates a new interval or provider request. Countdown fields are cached; unchanged strings and classes are not written repeatedly. Formatted date ranges are recalculated only when the saved dates change. Server time alignment stays consistent through slow responses and tab/visibility repaints.

The public feed remains 90 seconds, Shuffle's baseline remains 90 seconds, EmpireDrop honors its 300-second provider cache, placement arrows remain 45 seconds, and EmpireDrop admin reads remain 15 seconds. Existing conditional public responses can return a bodyless 304. No production dependency was added.

See `HTTP_UNIFORM_BENCHMARK.json` for the measured local request costs and its explicit limits. Those figures describe synthetic Flask request processing, not deployed host latency or provider availability.

## Deployment scope

This package contains source files and tests. It does not deploy the site or replace live state. The Update archive excludes data and private configuration. The Full Project archive includes the unchanged existing seed/configuration files but no live runtime state. Boss and arcade services remain removed.

The screenshot's Shuffle delay cannot be diagnosed from appearance alone. This release makes the available status and error easier to locate, but does not claim to repair an unobserved production API response. A recent successful provider confirmation must be checked on the deployed instance.
