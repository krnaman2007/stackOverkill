# Bug report

## Team
- **Team name:**
- **Members:**
- **Python version and operating system:**
- **AI tools used** (or "none"):

## Summary
| # | Short name | Stage | Ticket (or "none") | Fixed? |
|---|---|---|---|---|
| 1 | Decimal parser bug | 1 | HL-101 | Yes |
| 2 | Proportional allocation bug | 1 | HL-102 | Yes |
| 3 | Stale cached bug | 1 | HL-103 | Yes |
| 4 | quote cache shared bug | 1 | HL-106 | Yes |


## Bugs
Copy this block once for each bug.

### Bug 1: Decimal parser bug
- **Stage and ticket: 1 , HL101**
- **File and function: harbor/checkout/money.py, parse_amount**
- **Rule it breaks** (quote from `docs/`): The catalog feed writes prices like `12`, `12.5`, `12.50`, `1,299.05` or `-4.50` (a credit).
- **How to reproduce it** (a test or exact steps, and what happened before your fix): parse_amount("12.5") or test_fender_price_matches_supplier_sheet the result was 1205 instead of 1250
- **Why it happens:** .5 is parsing to 5 instead of 50
- **Your fix, and why it is correct:** add .ljust(2,'0') which add 2 character padding 
- **A tempting fix that would be wrong, and why:** just add a zero but it fail on 12.56 it will add a zero where no needed
- **How you checked your fix:**  by running the test.py
- **What you tried that did not work:** none
- **How you used AI on this bug** (tool, and the most useful hint it gave): ask about the sytax and bug confirmation

### Bug 2: Proportional allocation drops remainder cents
- **Stage and ticket:** Stage 1, HL-102
- **File and function:** `harbourline/harbor/checkout/discounts.py`, `allocate`
- **Rule it breaks** (quote from `docs/`):
    "The coupon discount is shared across goods lines in proportion to their amounts. Shares are whole cents and add up exactly to the discount.
    Round every share down, then give the spare cents one each to the lines that lost the largest fraction. On a tie, the earlier line wins."
    (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened before your fix):
    Run `test_allocate_distributes_remainder_cents` in `test_mine.py` (calls `allocate(100, [1, 1, 1])`). Before the fix, it returned `[33, 33, 33]`
    (sum `99`, dropping `1` cent) instead of `[34, 33, 33]`.
- **Why it happens:**
    Line 52 uses floor division `total_cents * w // weight_sum` for each weight and returns `shares` without distributing the `total_cents -
    sum(shares)` leftover cents.
- **Your fix, and why it is correct:**
    Compute `(q, r) = divmod(total_cents * w, weight_sum)` for each line, where `q` is the floored share and `r` is proportional to the lost fraction
    (`r / weight_sum`). Sort line indices by `(-r, i)` and add `1` cent to the first `total_cents - sum(shares)` lines. This guarantees `sum(shares) 
    == total_cents` and breaks ties by earliest line index.
- **A tempting fix that would be wrong, and why:**
    Giving all leftover cents to the first or last line (`shares[0] += spare`), which violates the largest-remainder rule (and can give multiple
    spare cents to one line); or rounding each share individually with `round_half_up`, which can overshoot or undershoot `total_cents`.
- **How you checked your fix:**
    Ran `python run_tests.py 1` including `test_mine.py` (`test_allocate_distributes_remainder_cents` and `test_coupon_discount_adds_up` in
    `tests/stage1/test_basic.py`).
- **What you tried that did not work:**
    Nothing — used largest-remainder allocation with `divmod`.
- **How you used AI on this bug** (tool, and the most useful hint it gave): ask about the sytax and bug confirmation

### Bug 3: Stale cached quotes after catalog price change
- **Stage and ticket:** Stage 1, HL-103
- **File and function:** `harbourline/harbor/checkout/quote.py`, `QuoteService.quote`
- **Rule it breaks** (quote from `docs/`):
    "A quote always reflects the current catalog prices, cart and coupon." (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened before your fix):
    Run `test_price_change_updates_cached_quote` in `test_mine.py` (or `test_price_change_shows_in_next_quote` in `tests/stage1/test_basic.py`):
    quote `[("ROPE-10", 1)]`, call `catalog.set_price("ROPE-10", 3000)`, then quote `[("ROPE-10", 1)]` again. Before the fix, the second quote still
    returned `gross_cents = 2400` instead of `3000`.
- **Why it happens:**
    `Catalog.set_price` increments `self.revision`, but `QuoteService.quote` builds its cache key as `key = (tuple(cart), coupon)` without
    `self.catalog.revision`. Previously quoted `(cart, coupon)` pairs keep hitting the stale `_cache` entry, while uncached pairs miss the cache and
    see the updated price.
- **Your fix, and why it is correct:**
    Include `self.catalog.revision` in the cache key:
    `key = (self.catalog.revision, tuple(cart), coupon)`
    Any price change via `set_price` bumps `revision` and misses stale entries, while repeated requests for an unchanged quote still hit `_cache`
    without extra catalog lookups.
- **A tempting fix that would be wrong, and why:**
    Removing `_cache` altogether. That would fix stale prices, but it would break the caching rule in `docs/stage1_rules.md` ("Asking again for an
    unchanged quote must not look products up again.") by calling `catalog.get()` on every repeated quote.
- **How you checked your fix:**
    Ran `python run_tests.py 1` including `test_price_change_updates_cached_quote` in `test_mine.py` and `test_price_change_shows_in_next_quote` in
    `tests/stage1/test_basic.py`.
- **What you tried that did not work:**
    Nothing — including `self.catalog.revision` in the cache key solved it directly.
- **How you used AI on this bug** (tool, and the most useful hint it gave): ask about the sytax and bug confirmation

### Bug 4: Class-level quote cache shared across separate storefronts
- **Stage and ticket:** Stage 1, HL-106
- **File and function:** `harbourline/harbor/checkout/quote.py`, `QuoteService` (`__init__`)
- **Rule it breaks** (quote from `docs/`):
    "Different shops (each with its own catalog) are completely independent." (`docs/stage1_rules.md`)
- **How to reproduce it** (a test or exact steps, and what happened before your fix):
    Run `test_separate_shops_do_not_share_cache` in `test_mine.py`: create two `QuoteService` instances with different `Catalog` prices for
    `"ROPE-10"` (`2400` and `3500`), and quote `("ROPE-10", 1)` on both. Before the fix, `shop_b` returned `2400` from `shop_a`'s cached entry (and
    `test_price_change_updates_cached_quote` also failed with `catalog.lookups == 0` because it hit `test_basic.py`'s cached entry).
- **Why it happens:**
    `_cache: dict = {}` was defined as a class attribute on `QuoteService` instead of an instance attribute, so all `QuoteService` instances shared
    one dictionary.
- **Your fix, and why it is correct:**
    Remove `_cache: dict = {}` from the class body and initialize `self._cache: dict = {}` inside `QuoteService.__init__`, giving each
    storefront/service its own isolated cache.
- **A tempting fix that would be wrong, and why:**
    Keying the shared class-level `_cache` by `id(self.catalog)`. Object IDs can be reused after garbage collection, and sharing a global class dict
    still leaks/retains state across unrelated test or service lifetimes.
- **How you checked your fix:**
    Ran `python run_tests.py 1` including `test_separate_shops_do_not_share_cache` and `test_price_change_updates_cached_quote` in `test_mine.py`.
- **What you tried that did not work:**
    Before moving `_cache` into `__init__`, `test_price_change_updates_cached_quote` failed with `AssertionError: 0 != 1` on `catalog.lookups` due to
    colliding with `test_basic.py` in the shared class cache.
- **How you used AI on this bug** (tool, and the most useful hint it gave): syntax ,confirmation bug and hits and guide

## Anything else
Problems you understood but did not fix, or anything you want the organizers to know.
