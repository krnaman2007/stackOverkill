# Bug report

## Team

- **Team name:** Bug Busters
- **Members:** Naman Kumar, Sanskar Gupta
- **Python version and operating system:** Python 3.14.7 , Windows 11
- **AI tools used** (or “none”): Antigravity

## Summary

| \#  | Short name                                                            | Stage | Ticket (or “none”) | Fixed? |
|:----|:----------------------------------------------------------------------|:------|:-------------------|:-------|
| 1   | Decimal parser bug                                                    | 1     | HL-101             | Yes    |
| 2   | Proportional allocation bug                                           | 1     | HL-102             | Yes    |
| 3   | Stale cached bug                                                      | 1     | HL-103             | Yes    |
| 4   | Quote cache shared bug                                                | 1     | HL-106             | Yes    |
| 5   | Cached quote mutation bug                                             | 1     | HL-104             | Yes    |
| 6   | Bulk discount split-lines bug                                         | 1     | HL-105             | Yes    |
| 7   | Event ordering across UTC offsets                                     | 2     | HL-201             | Yes    |
| 8   | Event IDs deduplicated across sources                                 | 2     | HL-202             | Yes    |
| 9   | Partial stock holds on failure                                        | 2     | HL-203             | Yes    |
| 10  | Shallow copies of stock snapshots                                     | 2     | HL-204             | Yes    |
| 11  | Incorrect handling of void events                                     | 2     | HL-205             | Yes    |
| 12  | Hold expiry uses wall-clock offsets / wrong boundary                  | 2     | HL-206             | Yes    |
| 13  | New idempotency key on each payment retry                             | 3     | HL-301             | Yes    |
| 14  | Concurrent orders oversell shared SKU                                 | 3     | HL-302             | Yes    |
| 15  | Coupon omitted from charged quote                                     | 3     | HL-303             | Yes    |
| 16  | Holds remain after payment timeout/decline                            | 3     | HL-304             | Yes    |
| 17  | Different SKUs stall during slow payment                              | 3     | HL-305             | Yes    |
| 18  | Cancelling one caller disrupts a shared submission                    | 3     | HL-306             | Yes    |
| 19  | Same order ID accepts a different request                             | 3     | HL-307             | Yes    |
| 20  | Partial and multi-SKU return amounts, tax, and shipping miscalculated | 4     | HL-401             | Yes    |
| 21  | Concurrent or pending returns over-claim units                        | 4     | HL-402             | Yes    |
| 22  | Retries and lost replies cause double refunds                         | 4     | HL-403             | Yes    |
| 23  | Restock uses fresh key and runs without refund confirmation           | 4     | HL-404             | Yes    |
| 24  | In-flight returns lost on restart and aborted on caller cancellation  | 4     | HL-405             | Yes    |
| 25  | Tax grouped and rounded incorrectly                                   | 1     | none               | Yes    |
| 26  | Historical refund tax recalculated using current rates                | 4     | none               | Yes    |
| 27  | List-style cart lines break quote cache key                           | 1     | none               | Yes    |
| 28  | Quote cache keeps entries from old catalog revisions                  | 1     | none               | Yes    |
| 29  | Amount parser accepts non-ASCII digits                                | 1     | none               | Yes    |
| 30  | Ledger cannot parse timestamps ending in Z                            | 2     | none               | Yes    |
| 31  | Cancellation during hold write can leave a stock hold                 | 3     | none               | Yes    |
| 32  | Unexpected payment errors can leave stock holds behind                | 3     | none               | Yes    |
| 33  | New caller can join an abandoned order submission                     | 3     | none               | Yes    |
| 34  | Background task exception may never be retrieved                      | 3     | none               | Yes    |
| 35  | Bulk discount test lacked assertions and unused import remained       | 1, 3  | none               | Yes    |

## Bugs

Copy this block once for each bug.

### Bug 1: Decimal parser bug

- **Stage and ticket: 1 , HL101**
- **File and function: harbor/checkout/money.py, parse_amount**
- **Rule it breaks** (quote from `docs/`): The catalog feed writes
  prices like `12`, `12.5`, `12.50`, `1,299.05` or `-4.50` (a credit).
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): parse_amount(“12.5”) or
  test_fender_price_matches_supplier_sheet the result was 1205 instead
  of 1250
- **Why it happens:** .5 is parsing to 5 instead of 50
- **Your fix, and why it is correct:** add .ljust(2,‘0’) which add 2
  character padding
- **A tempting fix that would be wrong, and why:** just add a zero but
  it fail on 12.56 it will add a zero where no needed
- **How you checked your fix:** by running the test.py
- **What you tried that did not work:** none
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): ask about the sytax and bug confirmation

### Bug 2: Proportional allocation drops remainder cents

- **Stage and ticket:** Stage 1, HL-102
- **File and function:** `harbourline/harbor/checkout/discounts.py`,
  `allocate`
- **Rule it breaks** (quote from `docs/`): “The coupon discount is
  shared across goods lines in proportion to their amounts. Shares are
  whole cents and add up exactly to the discount. Round every share
  down, then give the spare cents one each to the lines that lost the
  largest fraction. On a tie, the earlier line wins.”
  (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_allocate_distributes_remainder_cents` in
  `test_mine.py` (calls `allocate(100, [1, 1, 1])`). Before the fix, it
  returned `[33, 33, 33]` (sum `99`, dropping `1` cent) instead of
  `[34, 33, 33]`.
- **Why it happens:** Line 52 uses floor division
  `total_cents * w // weight_sum` for each weight and returns `shares`
  without distributing the `total_cents -     sum(shares)` leftover
  cents.
- **Your fix, and why it is correct:** Compute
  `(q, r) = divmod(total_cents * w, weight_sum)` for each line, where
  `q` is the floored share and `r` is proportional to the lost fraction
  (`r / weight_sum`). Sort line indices by `(-r, i)` and add `1` cent to
  the first `total_cents - sum(shares)` lines. This guarantees
  `sum(shares)      == total_cents` and breaks ties by earliest line
  index.
- **A tempting fix that would be wrong, and why:** Giving all leftover
  cents to the first or last line (`shares[0] += spare`), which violates
  the largest-remainder rule (and can give multiple spare cents to one
  line); or rounding each share individually with `round_half_up`, which
  can overshoot or undershoot `total_cents`.
- **How you checked your fix:** Ran `python run_tests.py 1` including
  `test_mine.py` (`test_allocate_distributes_remainder_cents` and
  `test_coupon_discount_adds_up` in `tests/stage1/test_basic.py`).
- **What you tried that did not work:** Nothing — used largest-remainder
  allocation with `divmod`.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): ask about the sytax and bug confirmation

### Bug 3: Stale cached quotes after catalog price change

- **Stage and ticket:** Stage 1, HL-103
- **File and function:** `harbourline/harbor/checkout/quote.py`,
  `QuoteService.quote`
- **Rule it breaks** (quote from `docs/`): “A quote always reflects the
  current catalog prices, cart and coupon.” (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_price_change_updates_cached_quote` in
  `test_mine.py` (or `test_price_change_shows_in_next_quote` in
  `tests/stage1/test_basic.py`): quote `[("ROPE-10", 1)]`, call
  `catalog.set_price("ROPE-10", 3000)`, then quote `[("ROPE-10", 1)]`
  again. Before the fix, the second quote still returned
  `gross_cents = 2400` instead of `3000`.
- **Why it happens:** `Catalog.set_price` increments `self.revision`,
  but `QuoteService.quote` builds its cache key as
  `key = (tuple(cart), coupon)` without `self.catalog.revision`.
  Previously quoted `(cart, coupon)` pairs keep hitting the stale
  `_cache` entry, while uncached pairs miss the cache and see the
  updated price.
- **Your fix, and why it is correct:** Include `self.catalog.revision`
  in the cache key: `key = (self.catalog.revision, tuple(cart), coupon)`
  Any price change via `set_price` bumps `revision` and misses stale
  entries, while repeated requests for an unchanged quote still hit
  `_cache` without extra catalog lookups.
- **A tempting fix that would be wrong, and why:** Removing `_cache`
  altogether. That would fix stale prices, but it would break the
  caching rule in `docs/stage1_rules.md` (“Asking again for an unchanged
  quote must not look products up again.”) by calling `catalog.get()` on
  every repeated quote.
- **How you checked your fix:** Ran `python run_tests.py 1` including
  `test_price_change_updates_cached_quote` in `test_mine.py` and
  `test_price_change_shows_in_next_quote` in
  `tests/stage1/test_basic.py`.
- **What you tried that did not work:** Nothing — including
  `self.catalog.revision` in the cache key solved it directly.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): ask about the sytax and bug confirmation

### Bug 4: Class-level quote cache shared across separate storefronts

- **Stage and ticket:** Stage 1, HL-106
- **File and function:** `harbourline/harbor/checkout/quote.py`,
  `QuoteService` (`__init__`)
- **Rule it breaks** (quote from `docs/`): “Different shops (each with
  its own catalog) are completely independent.” (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_separate_shops_do_not_share_cache` in
  `test_mine.py`: create two `QuoteService` instances with different
  `Catalog` prices for `"ROPE-10"` (`2400` and `3500`), and quote
  `("ROPE-10", 1)` on both. Before the fix, `shop_b` returned `2400`
  from `shop_a`’s cached entry (and
  `test_price_change_updates_cached_quote` also failed with
  `catalog.lookups == 0` because it hit `test_basic.py`’s cached entry).
- **Why it happens:** `_cache: dict = {}` was defined as a class
  attribute on `QuoteService` instead of an instance attribute, so all
  `QuoteService` instances shared one dictionary.
- **Your fix, and why it is correct:** Remove `_cache: dict = {}` from
  the class body and initialize `self._cache: dict = {}` inside
  `QuoteService.__init__`, giving each storefront/service its own
  isolated cache.
- **A tempting fix that would be wrong, and why:** Keying the shared
  class-level `_cache` by `id(self.catalog)`. Object IDs can be reused
  after garbage collection, and sharing a global class dict still
  leaks/retains state across unrelated test or service lifetimes.
- **How you checked your fix:** Ran `python run_tests.py 1` including
  `test_separate_shops_do_not_share_cache` and
  `test_price_change_updates_cached_quote` in `test_mine.py`.
- **What you tried that did not work:** Before moving `_cache` into
  `__init__`, `test_price_change_updates_cached_quote` failed with
  `AssertionError: 0 != 1` on `catalog.lookups` due to colliding with
  `test_basic.py` in the shared class cache.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): syntax ,confirmation bug and hits and guide

### Bug 5: Cached quote can be modified by callers

- **Stage and ticket:** Stage 1, HL-104
- **File and function:** `harbourline/harbor/checkout/quote.py`, `QuoteService.quote`
- **Rule it breaks:** The quote returned to the caller should not allow changes to affect the cached quote.
- **How to reproduce it:** Get a quote, add a `gift_message` field, and modify the quantity inside `lines`. Request the same quote again. Before the fix, both changes appeared in the second quote.
- **Why it happens:** `return self._cache[key]` returned the original cached dictionary directly. This allowed callers to modify the cached data, including nested dictionaries.
- **Your fix, and why it is correct:** Imported `deepcopy` from `copy` and changed the return statement to `return deepcopy(self._cache[key])`. This returns an independent copy of the quote, including nested lists and dictionaries.
- **A tempting fix that would be wrong, and why:** Using `.copy()` because it only creates a shallow copy. Nested data would still be shared.
- **How you checked your fix:** Ran `python -m pytest tests/stage1/test_basic.py -k cached_quote_is_not_mutated_by_caller -v`. The test passed.
- **What you tried that did not work:** A shallow copy would not protect nested data.
- **How you used AI on this bug:** Used AI to understand the shared data issue, confirm the cause, and identify the need for `deepcopy`.
### Bug 6: Bulk discount not applied across multiple lines of the same product

- **Stage and ticket:** Stage 1, HL-105
- **File and function:** `harbourline/harbor/checkout/quote.py`, `QuoteService._apply_bulk`
- **Rule it breaks:** Bulk discount applies when a customer buys 10 or more units of the same product in total, even if the quantity is split across multiple cart lines. The 5% discount is calculated on the combined quantity and shared across the lines using the coupon allocation rule.
- **How to reproduce it:** Add 6 units of the same product on one cart line and 4 units on another. Before the fix, the bulk discount was not applied because neither individual line reached the minimum quantity of 10.
- **Why it happens:** The original `_apply_bulk` method checked the quantity of each line separately instead of combining quantities for the same SKU.
- **Your fix, and why it is correct:** Grouped cart lines by SKU, calculated the total quantity for each product, and applied the bulk discount when the combined quantity reached 10. The discount was then distributed across the product's lines using `allocate()`.
- **A tempting fix that would be wrong, and why:** Applying the discount only to the first line or checking each line independently. This would not correctly handle split quantities.
- **How you checked your fix:** Added and ran `test_bulk_discount_split_lines` using 6 and 4 units of the same product. Also checked the discount allocation and related Stage 1 tests.
- **What you tried that did not work:** Checking each cart line separately did not detect the combined quantity.
- **How you used AI on this bug:** Used AI to understand the bulk discount rule, identify the grouping issue, and guide the smallest required code change.
### Bug 7: Event ordering is incorrect when timestamps have different UTC offsets

- **Stage and ticket:** Stage 2, HL-201
- **File and function:** `harbor/inventory/ledger.py`, `_sort_key`
- **Rule it breaks:** Events must be applied in the order they really
  happened. If two events happened at the same instant, sort by source
  name and then by sequence number.
- **How to reproduce it:** Replay events whose ISO 8601 timestamps use
  different UTC offsets. Sorting the timestamp strings directly can put
  them in the wrong chronological order.
- **Why it happens:** `_sort_key` originally compared the timestamp
  strings rather than the actual instants they represent.
- **Your fix, and why it is correct:** Parse `event["at"]` with
  `datetime.fromisoformat()` and sort by
  `(parsed_datetime, source, seq)`. Aware datetimes compare by their
  actual instants, so different UTC offsets are handled correctly;
  source and sequence still break ties.
- **A tempting fix that would be wrong, and why:** Sorting the original
  timestamp strings. Lexicographic order does not necessarily match
  chronological order when offsets differ.
- **How you checked your fix:** Ran the Stage 2 test suite; the Stage 2
  smoke tests passed.
- **What you tried that did not work:** Sorting the original timestamp
  strings; lexical order can differ from chronological order when
  offsets differ.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to reason about timezone-aware datetime ordering and
  identify that timestamps must be compared as actual instants.

### Bug 8: Event IDs from different sources were treated as duplicates

- **Stage and ticket:** Stage 2, HL-202
- **File and function:** `harbor/inventory/ledger.py`, `replay`
- **Rule it breaks:** Each source numbers its own events, so an
  `event_id` is unique only within that source.
- **How to reproduce it:** Provide events from two different sources
  that use the same `event_id`. Before the fix, the second event was
  skipped as a duplicate.
- **Why it happens:** The `seen` set originally stored only
  `event["event_id"]`, ignoring the source.
- **Your fix, and why it is correct:** Use
  `(event["source"], event["event_id"])` as the identity in the `seen`
  set. Events are now deduplicated only when both source and event ID
  match.
- **A tempting fix that would be wrong, and why:** Continuing to
  deduplicate by event ID alone would incorrectly discard valid events
  from another source.
- **How you checked your fix:** Ran the Stage 2 test suite; all reported
  Stage 2 smoke tests passed.
- **What you tried that did not work:** Deduplicating by event ID alone
  still discarded valid events from other sources.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to trace the duplicate check and identify that the
  source must be part of event identity.

### Bug 9: A failed stock reservation could leave a partial hold

- **Stage and ticket:** Stage 2, HL-203
- **File and function:** `harbor/inventory/reservations.py`,
  `ReservationBook.reserve`
- **Rule it breaks:** A hold is all or nothing: either every line is
  held or nothing changes. A cart may also list the same product on
  multiple lines.
- **How to reproduce it:** Request multiple cart lines where a later
  line cannot be fulfilled, or request the same SKU on multiple lines.
  The original code created the hold before completing all availability
  checks, so a failure could leave a partial hold.
- **Why it happens:** The method inserted an empty hold into
  `self._holds` and then checked and added lines one by one.
- **Your fix, and why it is correct:** Aggregate requested quantities by
  SKU, validate every aggregated quantity against available stock first,
  and only then create one hold containing the complete `wanted`
  mapping. If validation fails, no hold has been written.
- **A tempting fix that would be wrong, and why:** Creating the hold
  first and deleting it only after a detected failure is more fragile;
  validating all requested quantities before writing the hold directly
  preserves the all-or-nothing rule.
- **How you checked your fix:** Ran `python run_tests.py 2`; the Stage 2
  smoke tests passed.
- **What you tried that did not work:** Writing hold lines one by one
  and relying on cleanup leaves a partial-state risk; validation needs
  to happen before writing the hold.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to reason through the all-or-nothing reservation rule
  and the need to aggregate duplicate SKU lines before validation.

### Bug 10: Stock data was only shallow-copied

- **Stage and ticket:** Stage 2, HL-204
- **File and function:** `harbor/inventory/reservations.py`,
  `ReservationBook.__init__` and `snapshot`
- **Rule it breaks:** A snapshot is a copy. Changing it must not change
  the live figures, and the book must not change the data it was created
  from.
- **How to reproduce it:** Change a nested value such as
  `snapshot["ROPE-10"]["on_hand"]` or append to its `history` list. With
  a shallow copy, the original nested dictionary/list is shared.
- **Why it happens:** `dict(stock)` and `dict(self._stock)` copy only
  the outer dictionary.
- **Your fix, and why it is correct:** Use `copy.deepcopy(stock)` when
  storing the initial stock and `copy.deepcopy(self._stock)` when
  returning a snapshot. Nested dictionaries and lists are independent
  too.
- **A tempting fix that would be wrong, and why:** Using `dict()` or
  `.copy()` again would still leave nested objects shared.
- **How you checked your fix:** A dedicated nested-copy test was
  suggested. The Stage 2 smoke tests had passed, but they did not by
  themselves prove this nested-copy behavior.
- **What you tried that did not work:** A shallow `dict()` / `.copy()`
  still shares nested dictionaries and lists.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to distinguish shallow and deep copies and identify
  which nested mutable data must be independent.

### Bug 11: Void events did not cancel the original event correctly

- **Stage and ticket:** Stage 2, HL-205
- **File and function:** `harbor/inventory/ledger.py`, `replay`
- **Rule it breaks:** A `void` cancels the event from the same source
  whose ID equals `ref`, as if the cancelled event never happened,
  regardless of kind or event order. Neither the void nor the cancelled
  event appears in history. Voids are never themselves cancelled.
- **How to reproduce it:** Put a void before the event it references, or
  void a `stocktake`. The original reversal approach only subtracted a
  stored quantity when the referenced event had already been applied,
  and it could not undo a stocktake. It also recorded the void in
  history.
- **Why it happens:** The original replay logic processed a void as a
  negative adjustment at the point it appeared instead of excluding the
  referenced event from the replay altogether.
- **Your fix, and why it is correct:** First collect all `(source, ref)`
  pairs from void events. During replay, skip every void and every event
  whose `(source, event_id)` is in that cancelled set. Deduplicate event
  identities using the same source-and-ID pair. This makes the cancelled
  event behave as if it never happened, regardless of order or kind.
- **A tempting fix that would be wrong, and why:** Subtracting the
  original quantity when the void is encountered cannot correctly
  reverse every event type, especially `stocktake`, and fails when the
  void arrives first.
- **How you checked your fix:**
  `test_void_cancels_events_regardless_of_order_and_kind` passed.
- **What you tried that did not work:** Reversing an event when its void
  is encountered fails if the void appears first and cannot reliably
  reverse event types such as `stocktake`.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to trace replay ordering and derive the approach of
  collecting cancellations before applying events.

### Bug 12: Hold expiration did not use real elapsed time or expire at the exact boundary

- **Stage and ticket:** Stage 2, HL-206
- **File and function:** `harbor/inventory/reservations.py`, `_now` and
  `_purge`
- **Rule it breaks:** The clock returns an aware datetime whose UTC
  offset may change. All time limits are real elapsed time. A hold lasts
  15 minutes and is expired at exactly 15 minutes.
- **How to reproduce it:** Move the clock across a UTC-offset change, or
  advance it to exactly 15 minutes after the hold was created. The old
  comparison used `now > expires_at`, so a hold remained active at the
  exact expiry instant.
- **Why it happens:** The code did not normalize clock values to a
  common timezone and used a strict greater-than comparison.
- **Your fix, and why it is correct:** Convert `_clock()` to UTC with
  `.astimezone(timezone.utc)` and change the expiry check to
  `now >= expires_at`. This compares actual instants and expires the
  hold at the required boundary.
- **A tempting fix that would be wrong, and why:** Comparing local clock
  readings or retaining `>` would mishandle offset changes or leave a
  hold active for the exact 15-minute boundary.
- **How you checked your fix:** Ran `python run_tests.py 2`; all 7
  reported Stage 2 tests passed, including the corrected offset-change
  and exact-expiry cases.
- **What you tried that did not work:** Keeping local-offset comparisons
  and a strict `>` boundary does not satisfy elapsed-time semantics or
  expiry at exactly 15 minutes.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to reason about UTC normalization and the inclusive
  expiry boundary.

### Bug 13: Payment retries used a different idempotency key

- **Stage and ticket:** Stage 3, HL-301
- **File and function:** `harbor/dispatch/service.py`, `_take_payment`
- **Rule it breaks:** A customer must be charged at most once per
  submission. Payment is tried at most 3 times, and all tries for one
  submission must use one idempotency key. If the last try times out,
  the provider must be checked to see whether payment was taken.
- **How to reproduce it:** Simulate a lost payment reply. The provider
  may have taken the payment even though the client received
  `GatewayTimeout`. Retrying with a new key makes the provider treat the
  retry as a new payment and can charge the customer twice.
- **Why it happens:** The original code generated a new UUID inside the
  retry loop, so each attempt used a different key. It also raised
  immediately after the final timeout without checking the provider.
- **Your fix, and why it is correct:** Generate the idempotency key once
  before the retry loop and reuse it for every attempt. On the final
  timeout, call `await self.gateway.lookup(key)`; return the payment ID
  if one exists, otherwise raise `GatewayTimeout`. A later fresh
  submission gets a new key.
- **A tempting fix that would be wrong, and why:** Generating a fresh
  key for each retry defeats provider-side idempotency and can create
  duplicate charges.
- **How you checked your fix:** `test_lost_reply_charges_once` passed.
- **What you tried that did not work:** Creating a new key inside each
  retry would let the provider treat retries as separate payments.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to trace the retry flow and understand why one
  idempotency key must be reused across attempts, with a lookup after
  the final timeout.

### Bug 14: Two simultaneous orders could reserve the same last item

- **Stage and ticket:** Stage 3, HL-302
- **File and function:** `harbor/dispatch/service.py`, `_hold` and
  `DispatchService.__init__`
- **Rule it breaks:** Never hold or sell more than available. Orders
  with no product in common must not wait for each other. Orders with
  products in common must finish regardless of cart line order.
- **How to reproduce it:** Run two buyers concurrently, each requesting
  the one remaining `LAMP-LED`. Both can read the same available
  quantity before either writes its hold, causing the final on-hand
  stock to become `-1`.
- **Why it happens:** `_hold` performed a check followed by a write
  across separate `await` points, allowing both orders to pass the
  availability check.
- **Your fix, and why it is correct:** Maintain a separate
  `asyncio.Lock` per SKU. Acquire the locks for an order’s SKUs in
  sorted order, perform the availability checks and write the hold while
  holding them, and release every acquired lock in a `finally` block.
  This serializes orders sharing a SKU, allows unrelated SKUs to proceed
  independently, and avoids deadlocks caused by opposite cart ordering.
- **A tempting fix that would be wrong, and why:** One global lock would
  make unrelated orders wait for each other. Acquiring multiple SKU
  locks in cart order could deadlock when two carts list shared products
  in opposite orders.
- **How you checked your fix:** `test_two_buyers_one_lamp` passed.
- **What you tried that did not work:** A single global lock would block
  unrelated SKUs; acquiring per-SKU locks in cart order could deadlock.
  The `_hold` method was also initially indented outside
  `DispatchService` and had to be moved inside the class.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to identify the check-then-act race and reason about
  sorted per-SKU locks plus `finally` cleanup for cancellation and
  exceptions.

### Bug 15: Coupon was not included when calculating the order quote

- **Stage and ticket:** Stage 3, HL-303
- **File and function:** `harbor/dispatch/service.py`, `place_order`
- **Rule it breaks:** The amount charged must equal the quote total for
  that cart and coupon.
- **How to reproduce it:** Run `test_coupon_price_is_charged`. The
  expected charge was `8376`, but the service charged `9307`.
- **Why it happens:** `place_order` called `self.quotes.quote(cart)`
  without passing the supplied coupon, so the quote did not include the
  coupon discount.
- **Your fix, and why it is correct:** Pass the coupon to the quote
  call: `self.quotes.quote(cart, coupon)`. The amount used for payment
  now reflects the cart and coupon.
- **A tempting fix that would be wrong, and why:** Manually subtracting
  a discount in `place_order` would duplicate quote/discount logic and
  risk calculating a different total.
- **How you checked your fix:** The change was made in `service.py`; the
  Stage 3 smoke suite later reported all 4 tests passing.
- **What you tried that did not work:** Manually adjusting the payment
  amount in `place_order` would duplicate discount logic; the coupon
  belongs in the quote call.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to compare the charged amount with the expected
  coupon-adjusted quote and locate the missing coupon argument.

### Bug 16: A failed payment could leave the stock hold behind

- **Stage and ticket:** Stage 3, HL-304
- **File and function:** `harbor/dispatch/service.py`, `place_order`
- **Rule it breaks:** A failed submission must leave nothing held.
- **How to reproduce it:** Simulate a payment provider outage that ends
  in `GatewayTimeout`. The original `place_order` deleted the hold only
  for `PaymentDeclined`, so a timeout could leave the order’s stock
  reserved.
- **Why it happens:** The cleanup handler did not include
  `GatewayTimeout`.
- **Your fix, and why it is correct:** Handle `PaymentDeclined` and
  `GatewayTimeout` from `_take_payment` in the cleanup path, call
  `await self.warehouse.delete_hold(order_id)`, and re-raise the
  exception. Keep `commit_hold` on the successful-payment path only, so
  a successful payment does not have its hold deleted before commit.
- **A tempting fix that would be wrong, and why:** Putting `commit_hold`
  inside a broad `try` whose `except` deletes the hold can delete a hold
  after payment succeeded and cause `commit_hold` to fail with a
  missing-hold `KeyError`.
- **How you checked your fix:** After correcting the cleanup placement,
  `test_gateway_timeout_releases_hold` was added and passed. The
  complete Stage 3 suite later passed all 13 tests.
- **What you tried that did not work:** A broad exception handler around
  both payment and `commit_hold` deleted the hold after successful
  payment and caused `KeyError: 'o-1'`. Cleanup must run only for
  payment failures; commit belongs on the success path.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to diagnose the `KeyError`, distinguish payment failure
  from successful payment, and correct the placement of `delete_hold`
  versus `commit_hold`.

### Bug 17: Payment for one SKU blocked orders for unrelated SKUs

- **Stage and ticket:** Stage 3, HL-305
- **File and function:** `harbor/dispatch/service.py`, `_hold` and
  `_take_payment`
- **Rule it breaks:** An order waiting on payment for one SKU must not
  block an order for a different SKU. Orders sharing SKUs must still
  avoid overselling and deadlocks.
- **How to reproduce it:** Pause payment for an order containing one
  SKU, then submit another order for a different SKU. The second order
  should complete while the first payment remains paused.
- **Why it happens:** Holding a broad lock across the payment wait would
  serialize unrelated orders and unnecessarily stall them.
- **Your fix, and why it is correct:** Keep the per-SKU locks limited to
  availability checks and hold creation inside `_hold`, and release them
  in `finally` before payment processing. This lets unrelated SKU orders
  proceed while preserving sorted lock acquisition for overlapping SKUs.
- **A tempting fix that would be wrong, and why:** Keeping SKU locks
  held until payment completes would make unrelated work wait behind a
  slow payment.
- **How you checked your fix:**
  `test_slow_payment_does_not_stall_different_sku` and
  `test_opposite_sku_order_does_not_deadlock` passed. The complete
  `python run_tests.py 3` run passed all 13 tests.
- **What you tried that did not work:** No alternative implementation
  was retained; holding locks only around `_hold` avoids cross-SKU
  payment stalling.
- **How you used AI on this bug:** Used AI to discuss the lock issue and
  check the test cases.

### Bug 18: Cancelling one caller could disrupt a shared order submission

- **Stage and ticket:** Stage 3, HL-306
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService.place_order` and `_submit_order`
- **Rule it breaks:** Cancelling one caller must not cancel a shared
  submission while another caller is still waiting. Before the first
  payment request is sent, the submission should be cancelled and its
  hold cleaned up only when all callers have left. Once payment has
  started, the submission must continue in the background even if all
  callers cancel.
- **How to reproduce it:** Start a submission with delayed payment and
  cancel a caller. Also test two callers sharing one submission and
  cancel only one of them. The remaining caller must still receive the
  result; after payment starts, cancellation of all callers must not
  stop the payment submission.
- **Why it happens:** A caller directly awaiting the submission task
  could cancel work needed by other callers, and the service did not
  track active callers or whether payment had started.
- **Your fix, and why it is correct:** Store one in-flight task per
  order, count active callers, await the shared task through
  `asyncio.shield()`, and mark when the first payment request starts.
  When a caller leaves, decrement the count; cancel the submission only
  if no callers remain, payment has not started, and the task is still
  running. Clean up a hold if the submission is cancelled before
  payment.
- **A tempting fix that would be wrong, and why:** Cancelling the shared
  task whenever any caller cancels would interrupt other callers still
  waiting. Cancelling after payment starts could abandon a payment that
  may already have been taken.
- **How you checked your fix:**
  `test_cancel_before_payment_releases_hold` and
  `test_cancel_after_payment_does_not_stop_submission` passed. The
  complete `python run_tests.py 3` run passed all 13 tests.
- **What you tried that did not work:** No alternative implementation
  was retained; the shared task, caller count, and `asyncio.shield()`
  implement the required cancellation behavior.
- **How you used AI on this bug:** Used AI to discuss the cancellation
  cases and check the tests.

### Bug 19: Same order ID could be reused with a different cart or coupon

- **Stage and ticket:** Stage 3, HL-307
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService.place_order` and `_submit_order`
- **Rule it breaks:** Reusing an `order_id` with the same total quantity
  per product and the same coupon should reuse the existing
  submission/result. If the total quantity for any product or the coupon
  differs, raise `OrderConflict`. This check applies to both in-flight
  and completed orders. A failed submission does not reserve the order
  ID permanently.
- **How to reproduce it:** Complete an order, then submit the same
  `order_id` with a different quantity or coupon. Before the fix,
  `place_order` returned the old receipt without checking whether the
  new request matched. The same missing check existed while an order was
  still in flight.
- **Why it happens:** The original completed-order check returned
  `_completed[order_id]` immediately, and the in-flight path reused the
  existing submission without comparing the new cart or coupon.
- **Your fix, and why it is correct:** Added
  `_request_key(cart, coupon)`, which aggregates quantities by SKU and
  sorts the resulting SKU/quantity pairs before including the coupon.
  `place_order` compares this key against the stored request key for
  both completed and in-flight orders and raises `OrderConflict` on a
  mismatch. The request key is saved with the in-flight submission and
  recorded for completed orders only after success. Failed submissions
  remove their in-flight entry and do not create a completed record, so
  the order ID can be retried with a different request.
- **A tempting fix that would be wrong, and why:** Comparing the raw
  cart list would reject equivalent carts with different line ordering
  or split lines, such as two lines of one unit versus one line of two
  units. The rule compares total quantities per product, not the
  original line layout.
- **How you checked your fix:** Added four Stage 3 tests covering
  equivalent split quantities, different total quantities, different
  coupons, and a conflicting cart while the original submission is in
  flight. Ran `python run_tests.py 3`; all 13 tests passed.
- **What you tried that did not work:** No alternative implementation
  was retained; the request key uses aggregated quantities so equivalent
  cart representations match.
- **How you used AI on this bug:** Used AI to discuss the order ID
  checks and help review the tests.

### Bug 20: Partial and multi-SKU returns miscalculate amounts, tax, and shipping
- **Stage and ticket:** Stage 4, HL-401
- **File and function:** `harbourline/harbor/returns/service.py`, `ReturnsService.request_return` and `ReturnsService.record_sale`
- **Rule it breaks** (quote from `docs/`):
    > "A product's **paid amount** is the total of its discounted lines plus its share of tax. The tax charged on each tax class is shared across the
    returnable products of that class, in proportion to their discounted amounts, in the same way as a coupon (stage 1, rule 3). Products are ordered
    by their first line in the cart."
    > "After `k` of the `q` units of a product have been claimed, the total refund for that product is `paid × k / q`, rounded. Each return gets the
    difference from the previous total."
    > "Shipping is refunded once, as part of the return that claims the last unclaimed unit of all the goods in the order. Gift cards cannot be
    returned and do not count." (`docs/stage4_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened before your fix):
    Run `test_partial_returns_with_indivisible_paid_amount` and `test_multi_sku_order_refunds_shipping_once_and_allocates_tax` in
    `tests/stage4/test_mine.py` (and `test_returns_in_pieces_add_up` in `tests/stage4/test_basic.py`). Before the fix, returning 3 units worth `50`
    cents one by one refunded `17 + 17 + 17 = 51` cents instead of `50`, and returning 2 different SKUs separately refunded `shipping_cents` twice.
- **Why it happens:**
    1. `round_half_up(net, bought) * quantity` rounded per unit and multiplied, drifting from `net` when `net` is not divisible by `bought`.
    2. `tax_for([(lines[0]["tax_class"], amount)])` recomputed tax per return instead of allocating the order's actual tax per tax class across
    returnable products.
    3. `if before + quantity == bought:` checked only whether all units of the single returned SKU were returned, refunding `shipping_cents` once per
    SKU instead of once per order.
    4. `record_sale` stored `quote` by reference without `copy.deepcopy(quote)`, allowing caller mutations to affect later refunds.
- **Your fix, and why it is correct:**
    Deep-copy `quote` in `record_sale`; compute each product's `paid` amount in `_paid_for` by allocating each tax class's charged tax across
    returnable products (ordered by first appearance) using `allocate`; compute each return's product refund as `round_half_up(paid * (before +
    quantity), bought) - round_half_up(paid * before, bought)`; and add `shipping_cents` only when `total_returned + quantity == total_goods` across 
    all non-gift-card items in the order (skipping the provider call if `amount == 0`).
- **A tempting fix that would be wrong, and why:**
    Keeping `round_half_up(net, bought) * quantity` and dumping the rounding remainder onto the last unit of the SKU, or continuing to call
    `tax_for()` per return. That violates the cumulative `paid × k / q` rule on intermediate returns and can still mismatch the order's class-level
    rounded tax.
- **How you checked your fix:**
    Ran `python run_tests.py 4` including `tests/stage4/test_mine.py` and `tests/stage4/test_basic.py`.
- **What you tried that did not work:**
    Nothing — followed the cumulative `paid * k / q` and class-level `allocate` rules directly.
- **How you used AI on this bug** (tool, and the most useful hint it gave): guidance and confirmation


### Bug: Concurrent or pending returns over-claim units

- **Stage and ticket:** Stage 4, HL-402
- **File and function:** `harbourline/harbor/returns/service.py`,
  `ReturnsService.request_return` and `_claimed`
- **Rule it breaks** (quote from `docs/`): \> “A valid request
  **claims** its units at once, before any money moves. Its refund
  amount is fixed at that moment.” \> “Claimed units stay claimed,
  whether or not the refund has been confirmed. No units can be claimed
  twice.” (`docs/stage4_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_hl402_concurrent_returns_cannot_overclaim`
  and `test_hl402_pending_return_keeps_units_claimed` in
  `tests/stage4/test_mine.py`. Before the fix, two concurrent returns on
  a 1-unit order both succeeded, and a failed/pending return left the
  unit unclaimed for a new `return_id`.
- **Why it happens:** `_returned` only counted `"done"` entries in
  `self.journal`, which were appended after
  `await self._send_refund(...)` and
  `await     self.stock_desk.restock(...)`. Concurrent calls passed the
  quantity check before either wrote `"done"`, and pending calls wrote
  nothing to the journal.
- **Your fix, and why it is correct:** Append a `"claim"` entry to
  `self.journal` synchronously before any `await`, locking in
  `amount_cents`, `quantity`, and idempotency keys, and count `"claim"`
  entries in `_claimed` and `total_claimed`.
- **A tempting fix that would be wrong, and why:** Using an in-memory
  `set` or `asyncio.Lock` alone without writing `"claim"` to
  `self.journal`. That would not survive a process restart or keep units
  claimed after `RefundPending`.
- **How you checked your fix:** Ran `python run_tests.py 4` including
  `tests/stage4/test_mine.py`.
- **What you tried that did not work:** Nothing — persisting `"claim"`
  entries in `self.journal` before any `await` fixed both concurrency
  and pending claims.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): guidance and confirmation

### Bug: Retries and lost replies cause double refunds

- **Stage and ticket:** Stage 4, HL-403
- **File and function:** `harbourline/harbor/returns/service.py`,
  `ReturnsService.request_return` and `_send_refund`
- **Rule it breaks** (quote from `docs/`): \> “Try the refund at most 3
  times per request. If the last try times out, ask the provider whether
  it was made. If it was not, raise `RefundPending`.” \> “Sending the
  same return again resumes it. **Unlike a new order submission, it is
  the same refund**: same idempotency key and same amount.”
  (`docs/stage4_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run
  `test_hl403_lost_reply_uses_lookup_and_avoids_double_refund` in
  `tests/stage4/test_mine.py` with
  `RefundGateway(script=["lost_reply",     "lost_reply", "lost_reply"])`.
  Before the fix, `_send_refund` raised `RefundPending` even though the
  gateway had processed the refund, and retrying generated a new key and
  refunded a second time.
- **Why it happens:** `_send_refund` created a new `uuid.uuid4().hex`
  key on every call and never called
  `await self.gateway.lookup(refund_key)` after the 3rd `RefundTimeout`.
  `request_return` also only checked `"done"` entries for duplicate
  `return_id`s.
- **Your fix, and why it is correct:** Store a single `refund_key` in
  the `"claim"` journal entry, check `"claim"` at the start of
  `request_return` to validate/resume matching `return_id`s, and call
  `await self.gateway.lookup(refund_key)` after 3 timeouts before
  raising `RefundPending`.
- **A tempting fix that would be wrong, and why:** Retrying indefinitely
  or using `return_id` directly without persisting `refund_key` and
  checking `lookup()`. Calling `lookup()` prevents treating an
  already-made `"lost_reply"` refund as pending, and persisting
  `refund_key` in the journal ensures resumed attempts use the exact
  same key.
- **How you checked your fix:** Ran `python run_tests.py 4` including
  `tests/stage4/test_mine.py`.
- **What you tried that did not work:** Nothing — persisting
  `refund_key` and checking `gateway.lookup()` solved it.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): guidance and confirmation

### Bug: Restock uses fresh key and runs without confirmed-refund state

- **Stage and ticket:** Stage 4, HL-404
- **File and function:** `harbourline/harbor/returns/service.py`,
  `ReturnsService.request_return` and `_execute`
- **Rule it breaks** (quote from `docs/`): \> “Restock only after the
  refund is confirmed, and exactly once, even if an earlier attempt
  failed partway.” (`docs/stage4_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_hl404_restock_only_after_refund_and_once`
  in `tests/stage4/test_mine.py`. Before the fix, `restock` was called
  with a fresh `uuid.uuid4().hex` each time and had no journal
  checkpoint separating refund confirmation from restocking.
- **Why it happens:** `request_return` generated a new
  `uuid.uuid4().hex` on every call to `self.stock_desk.restock(...)` and
  did not record `"refunded"` or `"done"` checkpoints keyed to the
  claim.
- **Your fix, and why it is correct:** Persist `restock_key` on the
  `"claim"` entry, record a `"refunded"` entry only after `_send_refund`
  succeeds (or `amount_cents == 0`), and only then call
  `self.stock_desk.restock(claim["restock_key"], ...)` before appending
  `"done"`.
- **A tempting fix that would be wrong, and why:** Restocking before
  `_send_refund` or generating a new key on retry. Restocking first
  violates the rule when a refund is still pending, and a fresh key
  bypasses `StockDesk` deduplication.
- **How you checked your fix:** Ran `python run_tests.py 4` including
  `tests/stage4/test_mine.py`.
- **What you tried that did not work:** Nothing — persisting
  `restock_key` and `"refunded"`/`"done"` checkpoints fixed it.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): guidance and confirmation

### Bug: In-flight returns lost on restart and aborted on caller cancellation

- **Stage and ticket:** Stage 4, HL-405
- **File and function:** `harbourline/harbor/returns/service.py`,
  `ReturnsService.request_return` and `_execute`
- **Rule it breaks** (quote from `docs/`): \> “The process may stop at
  any moment. A new service given the same journal, gateway and stock
  desk must follow every rule above, including for returns that were in
  progress. Anything needed for this must be in the journal **before**
  the action it protects. Only append to it.” \> “A caller may be
  cancelled at any moment and must see the cancellation. Once a refund
  request has been sent, the return carries on to its normal end. Other
  callers are not affected.” (`docs/stage4_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Run `test_hl405_restart_resumes_pending_return` and
  `test_hl405_cancellation_lets_sent_refund_finish` in
  `tests/stage4/test_mine.py`. Before the fix, a restarted
  `ReturnsService` had no record of an in-flight return, and cancelling
  a caller aborted the refund/restock mid-flight.
- **Why it happens:** Nothing was appended to `self.journal` until
  `"done"` at the very end, and `request_return` awaited `_send_refund`
  and `restock` directly in the caller’s task.
- **Your fix, and why it is correct:** Append `"claim"`, `"refunded"`,
  and `"done"` to `self.journal` before each protected step so a new
  `ReturnsService` can resume from any point, and run `_execute` in an
  `asyncio.Task` stored in `self._inflight[return_id]` awaited via
  `asyncio.shield(task)` so cancelling a caller raises `CancelledError`
  to that caller without stopping the return or affecting other callers.
- **A tempting fix that would be wrong, and why:** Catching
  `asyncio.CancelledError` and returning normally, or not using
  `asyncio.shield`. Swallowing `CancelledError` breaks the rule that the
  cancelled caller must see the cancellation, while omitting
  `asyncio.shield` cancels the underlying task.
- **How you checked your fix:** Ran `python run_tests.py 4` including
  `tests/stage4/test_mine.py`.
- **What you tried that did not work:** Nothing — journal checkpoints
  plus `asyncio.create_task` + `asyncio.shield` handled both restarts
  and cancellation.
- **How you used AI on this bug** (tool, and the most useful hint it
  gave): guidance and confirmation bugs

## Bug 25: Tax was rounded separately for each line and used the wrong rounding method

- **Stage and ticket:** Stage 1, none

- **File and function:** `harbor/checkout/tax.py`, `tax_for` (and the
  new `tax_by_class` helper)

- **Rule it breaks:** Taxable amounts must be combined by tax class and
  tax must be rounded once for each class. Monetary rounding must use
  half-up rounding, rather than Python’s default half-to-even `round()`.

- **How to reproduce it** (a test or exact steps, and what happened
  before your fix): Call `tax_for([("standard", 1), ("standard", 6)])`.
  The old line-by-line calculation rounded each line to zero, returning
  `0`, while grouping the taxable amount gives 7 cents and tax of 1
  cent. The half-up cases can also be checked with
  `tax_for([("standard", 200)])`, which should return `17`, and
  `tax_for([("standard", 1000)])`, which should return `83`.

- **Why it happens:** The original implementation calculated and rounded
  tax separately for every line instead of adding taxable amounts for
  the same tax class first. It also used Python’s built-in `round()`,
  which uses half-to-even rounding and can produce a different result
  from the required half-up rule.

- **Your fix, and why it is correct:** Added `tax_by_class()` to total
  taxable cents by tax class and calculate the tax once for each class
  using `round_half_up()` from `harbor.checkout.money`. Updated
  `tax_for()` to return the sum of those per-class tax amounts. This
  follows the class-level rounding rule and uses the project’s required
  monetary rounding method. An empty input returns `0`, and the helper
  consumes a one-shot generator only once.

- **A tempting fix that would be wrong, and why:** Rounding each line
  with `round_half_up()` would still violate the rule to round once per
  tax class. Keeping Python’s `round()` would also retain half-to-even
  behavior.

- **How you checked your fix:** Added and ran tests for grouping lines
  by tax class and for half-up rounding. Both tests passed.

- **What you tried that did not work:** Rounding each line independently
  does not give the required class-level result.

- **How you used AI on this bug** (tool, and the most useful hint it
  gave): Used AI to confirm the rounding and grouping issue, understand
  the required tax calculation, and guide the implementation and test
  cases.

### Bug 26: Historical refunds used current tax rates instead of the tax charged at sale

- **Stage and ticket:** Stage 4, none
- **File and function:** `harbor/checkout/quote.py`,
  `harbor/returns/service.py`, `ReturnsService.record_sale` and
  `_paid_for`
- **Rule it breaks:** A refund must be based on the amount actually paid
  for the original sale. Changing tax rates later must not change the
  tax portion of an earlier sale.
- **How to reproduce it:** Record a sale, change the tax rates, and then
  request a refund. Before the fix, the refund calculation could use the
  new rates rather than the tax charged when the sale was recorded.
- **Why it happens:** The saved sale quote did not retain the
  per-tax-class tax amounts needed by the return calculation.
  `_paid_for` recalculated tax using the current global `RATES`.
- **Your fix, and why it is correct:** Save the quote’s `tax_by_class`
  breakdown with the recorded sale and use that saved breakdown when
  calculating refunds. Keep a fallback for older journal entries that do
  not contain the field. This preserves the original tax amounts for
  newly recorded sales without breaking older records.
- **A tempting fix that would be wrong, and why:** Always using the
  current `RATES` would continue to change historical refund amounts
  when rates are updated. Removing the fallback would also make older
  saved sales without `tax_by_class` unreadable.
- **How you checked your fix:** Ran `python run_tests.py 4`; the
  reported Stage 4 tests passed.
- **What you tried that did not work:** Recomputing tax from the current
  rate table does not preserve the original sale’s tax.
- **How you used AI on this bug:** Used AI to trace how sale quotes are
  stored and later used by returns, and to identify the need to save the
  tax breakdown.

### Bug 27: List-style cart lines caused the quote cache key to fail

- **Stage and ticket:** Stage 1, none
- **File and function:** `harbor/checkout/quote.py`,
  `QuoteService.quote`
- **Rule it breaks:** The quote service should accept cart lines
  represented as SKU/quantity pairs, including pairs supplied as lists.
- **How to reproduce it:** Call `quote()` with a cart such as
  `[["FEND-S", 1]]`. Before the fix, building the cache key raised
  `TypeError: unhashable type: 'list'`.
- **Why it happens:** `tuple(cart)` converted only the outer cart. The
  inner list-style lines remained lists and could not be used inside the
  dictionary cache key.
- **Your fix, and why it is correct:** Build the key using
  `tuple(tuple(line) for line in cart)`. This converts each inner pair
  to a hashable tuple while leaving the cart data passed to the quote
  builder unchanged.
- **A tempting fix that would be wrong, and why:** Converting only the
  outer cart with `tuple(cart)` leaves inner lists unhashable, so the
  same error remains.
- **How you checked your fix:** Added and ran
  `test_quote_cache_accepts_list_style_cart_lines`; the test passed.
- **What you tried that did not work:** Converting only the outer
  sequence did not make the inner list items hashable.
- **How you used AI on this bug:** Used AI to trace the cache-key
  construction and identify why the inner lists were still unhashable.

### Bug 28: Quote cache retained entries from older catalog revisions

- **Stage and ticket:** Stage 1, none
- **File and function:** `harbor/checkout/quote.py`,
  `QuoteService.__init__` and `QuoteService.quote`
- **Rule it breaks:** A quote must reflect the current catalog while
  unchanged quotes should still benefit from caching.
- **How to reproduce it:** Create a quote, change the catalog revision,
  and request the same cart again. Before the fix, entries from the
  previous revision remained in `_cache`.
- **Why it happens:** Including the catalog revision in the cache key
  prevents an old entry from being used for the new revision, but it
  does not remove old entries from the cache.
- **Your fix, and why it is correct:** Track the revision used by the
  cache. When `catalog.revision` changes, clear `_cache` and update the
  tracked revision before creating the next key. Unchanged revisions
  continue to use the cache normally.
- **A tempting fix that would be wrong, and why:** Removing caching
  entirely would avoid stale entries but would also discard the required
  cache behavior for unchanged quotes.
- **How you checked your fix:** Added and ran
  `test_quote_cache_clears_old_catalog_revisions`; it checked that the
  cache contains only entries for the current revision.
- **What you tried that did not work:** Adding the revision to the key
  alone prevented stale hits but left old-revision entries stored.
- **How you used AI on this bug:** Used AI to distinguish between
  preventing stale cache hits and actually clearing obsolete cache
  entries.

### Bug 29: Amount parser accepted non-ASCII digits

- **Stage and ticket:** Stage 1, none
- **File and function:** `harbor/checkout/money.py`, `parse_amount`
- **Rule it breaks:** The amount parser should accept the supported
  price format using ordinary ASCII digits.
- **How to reproduce it:** Pass Arabic-Indic or Devanagari digits, such
  as `parse_amount("١٢")` or `parse_amount("१२")`. Before the fix, the
  regular expression’s `\d` could match these Unicode digits.
- **Why it happens:** In Python regular expressions, `\d` matches
  Unicode decimal digits by default, not only `0` through `9`.
- **Your fix, and why it is correct:** Replace `\d` in the amount
  pattern with `[0-9]` for the integer and fractional parts. This
  restricts accepted digits to the ASCII format while retaining the
  existing separators and decimal rules.
- **A tempting fix that would be wrong, and why:** Converting arbitrary
  Unicode digits before validation would silently broaden the accepted
  input format instead of enforcing the parser’s specified format.
- **How you checked your fix:** Added a test that expects `ValueError`
  for Arabic-Indic and Devanagari digit strings. The final result of the
  focused test run was not recorded here.
- **What you tried that did not work:** The original `\d` pattern
  continued to accept Unicode decimal digits.
- **How you used AI on this bug:** Used AI to confirm the behavior of
  `\d` and identify the minimal regular-expression change.

### Bug 30: Ledger timestamp parsing failed for ISO timestamps ending in Z

- **Stage and ticket:** Stage 2, none
- **File and function:** `harbor/inventory/ledger.py`, `_sort_key`
- **Rule it breaks:** Valid UTC timestamps must be accepted and events
  must still be ordered by their actual time, source, and sequence.
- **How to reproduce it:** Replay events whose `at` values end with `Z`,
  for example `2026-12-05T10:30:00Z`. On the supported Python version,
  passing the trailing `Z` directly to `datetime.fromisoformat()` can
  fail.
- **Why it happens:** The parser path passed the timestamp string
  directly to `datetime.fromisoformat()` without normalizing the UTC
  designator.
- **Your fix, and why it is correct:** If the timestamp ends with `Z`,
  replace that final character with `+00:00` before parsing. The
  resulting datetime remains timezone-aware and represents the same UTC
  instant.
- **A tempting fix that would be wrong, and why:** Removing the `Z`
  without adding an offset would turn the value into a naive datetime
  and lose its explicit UTC meaning.
- **How you checked your fix:** Added a replay-based test with two
  Z-suffixed events and assertions for the resulting stock and history
  order. The final result of the focused test run was not recorded here.
- **What you tried that did not work:** Passing the trailing `Z`
  directly to the parser was not compatible with the Python version
  being used.
- **How you used AI on this bug:** Used AI to identify the parser
  compatibility issue and keep the parsed timestamp timezone-aware.

### Bug 31: Cancellation during a hold write could leave a stock hold behind

- **Stage and ticket:** Stage 3, none
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService._submit_order`
- **Rule it breaks:** If a submission is cancelled before payment
  starts, any stock hold it created must be cleaned up.
- **How to reproduce it:** Pause `warehouse.write_hold`, cancel the
  submission while the write is in progress, and then allow the write
  operation to complete. Without correct cleanup tracking, the hold
  could be written after the cleanup flag was still false.
- **Why it happens:** `hold_created` was set only after
  `await self._hold(...)` returned. Cancellation during the awaited
  write could prevent that assignment even if the hold write had taken
  effect.
- **Your fix, and why it is correct:** Set `hold_created = True`
  immediately before awaiting `_hold`. The `finally` block can then
  attempt the hold cleanup if cancellation or another exception occurs
  during the hold operation. The warehouse deletion is safe to use as
  the cleanup step for this path.
- **A tempting fix that would be wrong, and why:** Setting the flag only
  after `_hold` returns leaves the cancellation window open. Removing
  the hold record from `_inflight` early would not clean up a hold that
  is still being written.
- **How you checked your fix:** Added a focused
  cancellation-during-hold-write test. Its final passing result was not
  recorded here.
- **What you tried that did not work:** Tracking hold creation only
  after the awaited operation completed did not cover cancellation
  during the write.
- **How you used AI on this bug:** Used AI to trace the cancellation
  timing around the awaited hold write and identify where the cleanup
  flag must be set.

### Bug 32: Unexpected payment errors could leave stock holds behind

- **Stage and ticket:** Stage 3, none
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService._submit_order`
- **Rule it breaks:** A hold must be released when payment has not
  succeeded, including when the payment provider raises an unexpected
  exception. A hold must not be released after payment succeeds.
- **How to reproduce it:** Make the payment call raise a generic
  exception rather than `PaymentDeclined` or `GatewayTimeout`. Before
  the fix, cleanup that handled only the known payment exceptions could
  leave the hold behind.
- **Why it happens:** Cleanup was tied to specific payment exception
  types rather than the actual state of the submission.
- **Your fix, and why it is correct:** Track `payment_succeeded`,
  initially false, and set it to true immediately after `_take_payment`
  returns successfully. In `finally`, delete the hold only when a hold
  was created and payment has not succeeded. This handles unexpected
  pre-success failures without deleting a hold after a successful charge
  if the later commit step fails.
- **A tempting fix that would be wrong, and why:** Deleting the hold for
  every exception, including an exception from `commit_hold`, could
  release stock after the customer has already been charged.
- **How you checked your fix:** Added tests for an unexpected payment
  error and for a commit failure after successful payment. The final
  result of these focused tests was not recorded here.
- **What you tried that did not work:** Cleaning up only
  `PaymentDeclined` and `GatewayTimeout` did not cover generic payment
  failures.
- **How you used AI on this bug:** Used AI to separate payment failure
  from post-payment commit failure and place cleanup behind an explicit
  success flag.

### Bug 33: A new caller could join an abandoned order submission

- **Stage and ticket:** Stage 3, none
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService.place_order`
- **Rule it breaks:** A new caller must not join a submission that has
  already been abandoned and is being cancelled. It should be able to
  retry after the old submission has finished cleaning up.
- **How to reproduce it:** Cancel the last caller before payment starts,
  then immediately call `place_order` again with the same `order_id` and
  request while the old task is still running its cancellation cleanup.
- **Why it happens:** The old task can remain in `_inflight` until its
  `finally` block finishes. A new caller that simply awaits that task
  through `asyncio.shield()` can receive its `CancelledError` instead of
  starting a fresh submission.
- **Your fix, and why it is correct:** Mark the submission as
  `abandoned` when its last caller leaves before payment. If a new
  caller finds that submission, wait for the old task to finish using
  `asyncio.wait({old_task})`, then loop back and check completed and
  in-flight state again. This avoids joining the cancelled task and lets
  its cleanup finish before a replacement submission is created.
- **A tempting fix that would be wrong, and why:** Removing the old
  `_inflight` entry immediately could allow a new task to start before
  the old task’s hold cleanup finishes. The old task could then
  interfere with the new submission’s state.
- **How you checked your fix:** Added the abandoned-submission retry
  handling and discussed the race around old-task cleanup. A final
  focused test result was not recorded here.
- **What you tried that did not work:** Letting the new caller await the
  abandoned task could propagate the old task’s cancellation to the new
  caller.
- **How you used AI on this bug:** Used AI to trace the timing between
  caller cancellation, `_inflight` cleanup, and a new request for the
  same order ID.

### Bug 34: Background submission task exceptions could go unretrieved

- **Stage and ticket:** Stage 3, none
- **File and function:** `harbor/dispatch/service.py`,
  `DispatchService.place_order` and task creation
- **Rule it breaks:** Exceptions raised by background tasks must be
  retrieved, even when no caller remains to await the task. Active
  callers must still receive the original exception.
- **How to reproduce it:** Start an order, cancel the caller after
  payment has started, and then make the background submission fail. If
  no caller is awaiting the task when it fails, asyncio can report
  `Task exception was never retrieved`.
- **Why it happens:** The task can continue after all callers have
  stopped awaiting it, and no code necessarily retrieves its exception.
- **Your fix, and why it is correct:** Attach a done callback when
  creating the task. The callback checks `task.cancelled()` first and
  calls `task.exception()` only for non-cancelled tasks. Retrieving the
  exception in a done callback prevents the unhandled-task warning; it
  does not change what an active `await` on the task receives.
- **A tempting fix that would be wrong, and why:** Catching and
  suppressing exceptions inside `_submit_order` would hide failures from
  callers that are still awaiting the task. The callback retrieves the
  exception without changing the task’s result or exception.
- **How you checked your fix:** Added
  `test_background_task_exception_is_retrieved`, which captures the
  event loop’s exception handler and checks for the unretrieved-task
  warning. The test and full suite still need a confirmed run.
- **What you tried that did not work:** Relying only on callers to
  retrieve the exception is insufficient when all callers have cancelled
  or left.
- **How you used AI on this bug:** Used AI to reason through the asyncio
  task lifecycle and identify a done callback that retrieves exceptions
  without swallowing them.

### Bug 35: Bulk discount test had no assertions, and Stage 3 had an unused import

- **Stage and ticket:** Stage 1 and Stage 3, none
- **File and function:** `tests/stage1/test_basic.py`,
  `CheckoutSmokeTests.test_bulk_discount_split_lines`;
  `tests/stage3/test_basic.py` imports
- **Rule it breaks:** Tests should verify the expected result rather
  than only print it, and test files should not keep unused imports.
- **How to reproduce it:** Run the existing bulk discount test. Before
  the change, it printed the quote lines and discount amount but did not
  assert either expected value, so an incorrect result could still pass.
  The Stage 3 test file also imported `pytest` without using it.
- **Why it happens:** The bulk discount test was left as a manual
  inspection test, and the Stage 3 import was no longer needed.
- **Your fix, and why it is correct:** Replace the print statements with
  assertions that `quote["discount_cents"]` equals `925` and the sum of
  `line["net_cents"]` equals `17575`. Remove the unused `pytest` import
  from `tests/stage3/test_basic.py`; keep `gc`, which is used by the
  background-task test.
- **A tempting fix that would be wrong, and why:** Keeping the print
  statements would not make the test fail when the discount or net total
  is wrong. Removing `gc` as well would break the test that calls
  `gc.collect()`.
- **How you checked your fix:** Updated both test files with the
  assertions and import cleanup. The full test suite has not yet been
  confirmed after these final test-file changes.
- **What you tried that did not work:** Printing values alone did not
  verify the expected totals.
- **How you used AI on this bug:** Used AI to identify the missing
  assertions and distinguish the unused import from imports still needed
  by the tests.

## Anything else

- Added and ran `test_gateway_timeout_releases_hold` for HL-304.
- The Stage 2 HL-204 nested-copy case still needs a separate test.
- After HL-305, HL-306 and HL-307, all 13 tests passed with
  `python run_tests.py 3`.
- If an HL-307 submission fails, the same `order_id` can be used again
  with a different cart or coupon.
- Added Stage 1 coverage for list-style cart lines and clearing
  quote-cache entries after a catalog revision.
- Added parser coverage for rejecting non-ASCII digits; the final
  focused test result was not recorded.
- Added a replay-based test for timestamps ending in `Z`; the final
  focused test result was not recorded.
- Added dispatch tests for cancellation during hold creation, unexpected
  payment errors, and commit failure after payment. Their final results
  were not recorded.
- Added `test_background_task_exception_is_retrieved`; it and the full
  suite still need a confirmed run.
- Updated the bulk-discount test to assert the expected discount and net
  total, and removed the unused `pytest` import from the Stage 3 test
  file. The full suite has not yet been confirmed after these changes.
