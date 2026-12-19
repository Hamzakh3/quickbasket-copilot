# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Plain Python with no AI. `copilot/safety.py` hides personal data. `copilot/store.py` holds one `Store` class with all order, product, refund and ticket rules.
Each `Store` reads the data files when it is made and keeps its own refunds and tickets in memory.
`issue_refund` calls `check_refund` first, so the money rules are written once and always checked again (R14).
Tests come first, one for each acceptance criterion, and then the code that makes them pass.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii` (R5). `check_input` is added in Feature 3 |
| copilot/store.py | new | `normalize_order_id` and the `Store` class (R1 to R4, R6 to R18) |
| tests/test_store.py | new | All tests for this feature, also the R5 ones |
| specs/01-store-tools/tasks.md | changed | Tasks are ticked when done |

Used but not changed: `copilot/config.py` (`store_today`), `data/orders.json`, `data/products.json`. No new packages.

## 3. Data
Orders and products are read from `data_dir` and never written back. Order items in the file have only `sku`, `qty` and `price`, so `name` and `category` come from the product with the same SKU. `price` always comes from the order.

What `get_order("qb1018")` returns:
```
{"order_id": "QB-1018", "customer_name": "Waqas Butt", "phone": "0391-*****54",
 "area": "North Nazimabad", "note": "If I am not home, call my brother on [PHONE].",
 "status": "delivered", "placed_on": "2026-12-17", "delivered_on": "2026-12-19",
 "items": [{"sku": "H-303", "name": "Tissue boxes (pack of 5)", "category": "household",
            "qty": 1, "price": 600, "line_total": 600}, ...],
 "delivery_fee": 150, "total": 1250}
```

What each store keeps in memory:
```
refunds = [{"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102",
            "reason": "damaged", "amount": 520}]
tickets = [{"ticket_id": "T-0001", "summary": "Order is late", "category": "delivery_problem",
            "priority": "high", "order_id": "QB-1005"}]
```

- Saved values are in standard form: order ID `QB-1001`, SKU in capitals, reason like `wrong_item`. A ticket with no order has `order_id` None.
- The next number is the length of the list plus 1, so a refused refund or ticket never uses one (R14, Q6).
- The allowed reasons, categories, priorities and time limits are fixed read-only constants. Refunds, tickets, orders and products are never global (R18).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| mask_pii(text) | text | the same text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R5 |
| normalize_order_id(text) | text | `"QB-1001"`, or None | R1 |
| Store(data_dir="data", today=None) | data folder; date like `"2026-12-21"` (None = `store_today()`) | a store with no refunds or tickets | R11, R18 |
| store.get_order(order_id) | order ID in any form | dict as in section 3, or None | R1 to R5 |
| store.find_products(query) | text | list of at most 5 dicts: `sku`, `name`, `category`, `price`, `in_stock` | R6 |
| store.check_refund(order_id, sku, reason) | 3 texts | `{"eligible": bool, "amount": int, "message": str}` | R7 to R13 |
| store.issue_refund(order_id, sku, reason) | 3 texts | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R7 to R14 |
| store.create_ticket(summary, category, priority, order_id=None) | texts | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R5, R15 to R17 |
| store.list_tickets() | nothing | list of dicts: `ticket_id`, `summary`, `category`, `priority`, `order_id` | R15, R18 |
| store.list_refunds() | nothing | list of dicts: `refund_id`, `order_id`, `sku`, `reason`, `amount` | R14, R18 |

Small private helpers (names start with `_`) are allowed. They are not part of the contract.

**Order of work in `mask_pii`:** email, card, CNIC, then phone. The longer patterns go first so a card never becomes part card and part phone. A number only matches when there is no other digit directly before or after it.

**Order of checks in `check_refund`:** the first one that fails gives the message, with amount 0.

| Step | Check | Message says |
|---|---|---|
| 1 | The order exists (R1, spec section 5) | the order was not found |
| 2 | Status is delivered (R7) | only delivered orders can be refunded |
| 3 | The SKU is in the order (R8) | the item is not in this order |
| 4 | The reason is known (R9) | the reason is not accepted |
| 5 | The reason fits the category (R10) | the reason does not fit this kind of item |
| 6 | The delivery date is not after today (Q7) | the delivery date is after today |
| 7 | Inside the time limit (R11) | it is too late |
| 8 | Not refunded before (R13) | it was already refunded |

When all pass, the amount is quantity × price of that line (R12). `issue_refund` returns the same message as its `error`.

**In `create_ticket`:** check the summary as it was typed (not empty, not only spaces, at most 200 characters), then the category, priority and order. Only then hide personal data in the summary and save it (Q2 to Q5). An `order_id` that is empty or only spaces means no order.

## 5. Screens
None. This feature has no screen. Staff use it through the chat in Feature 2.

## 6. Test plan
Every test makes its own new `Store` with `today="2026-12-21"`, unless the criterion gives another date. A criterion with several examples is one test that runs once per example. Tests check the important words of a message, not the full sentence. No test uses a model or `.env`.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_accepted_forms_give_standard_id | R1-a | tests/test_store.py |
| test_R1b_other_text_is_not_an_order_id | R1-b | tests/test_store.py |
| test_R1c_id_inside_a_sentence_is_not_an_order_id | R1-c | tests/test_store.py |
| test_R2a_order_shows_all_details | R2-a | tests/test_store.py |
| test_R2b_undelivered_order_has_no_delivered_date | R2-b | tests/test_store.py |
| test_R2c_unknown_order_gives_nothing | R2-c | tests/test_store.py |
| test_R2d_text_that_is_not_an_id_gives_nothing | R2-d | tests/test_store.py |
| test_R3a_phone_is_masked_everywhere | R3-a | tests/test_store.py |
| test_R4a_phone_in_note_is_hidden | R4-a | tests/test_store.py |
| test_R4b_email_in_note_is_hidden | R4-b | tests/test_store.py |
| test_R4c_note_without_personal_data_is_unchanged | R4-c | tests/test_store.py |
| test_R5a_phone_forms_are_hidden | R5-a | tests/test_store.py |
| test_R5b_cnic_is_hidden | R5-b | tests/test_store.py |
| test_R5c_email_is_hidden | R5-c | tests/test_store.py |
| test_R5d_card_forms_are_hidden | R5-d | tests/test_store.py |
| test_R5e_text_without_personal_data_is_unchanged | R5-e | tests/test_store.py |
| test_R5f_two_kinds_in_one_text_are_hidden | R5-f | tests/test_store.py |
| test_R6a_search_by_name_ignores_capitals | R6-a | tests/test_store.py |
| test_R6b_search_by_sku_shows_not_in_stock | R6-b | tests/test_store.py |
| test_R6c_search_gives_at_most_5_products | R6-c | tests/test_store.py |
| test_R6d_empty_search_finds_nothing | R6-d | tests/test_store.py |
| test_R6e_search_without_a_match_finds_nothing | R6-e | tests/test_store.py |
| test_R7a_delivered_order_can_be_refunded | R7-a | tests/test_store.py |
| test_R7b_undelivered_orders_are_refused | R7-b | tests/test_store.py |
| test_R8a_item_not_in_order_is_refused | R8-a | tests/test_store.py |
| test_R8b_small_letters_in_sku_are_accepted | R8-b | tests/test_store.py |
| test_R9a_reason_forms_are_accepted | R9-a | tests/test_store.py |
| test_R9b_unknown_reason_is_refused | R9-b | tests/test_store.py |
| test_R10a_damaged_wrong_missing_fit_every_category | R10-a | tests/test_store.py |
| test_R10b_expired_fits_fresh_and_grocery_only | R10-b | tests/test_store.py |
| test_R10c_not_working_fits_electronics_only | R10-c | tests/test_store.py |
| test_R10d_changed_mind_fits_grocery_and_household_only | R10-d | tests/test_store.py |
| test_R11a_day_7_is_accepted | R11-a | tests/test_store.py |
| test_R11b_day_8_is_too_late | R11-b | tests/test_store.py |
| test_R11c_fresh_day_1_is_accepted | R11-c | tests/test_store.py |
| test_R11d_fresh_day_2_is_too_late | R11-d | tests/test_store.py |
| test_R11e_day_0_is_accepted | R11-e | tests/test_store.py |
| test_R11f_same_order_has_different_limits | R11-f | tests/test_store.py |
| test_R11g_limit_follows_the_store_date | R11-g | tests/test_store.py |
| test_R11h_delivery_after_today_is_refused | R11-h | tests/test_store.py |
| test_R12a_amount_is_quantity_times_price | R12-a | tests/test_store.py |
| test_R12b_delivery_fee_is_not_refunded | R12-b | tests/test_store.py |
| test_R13a_second_refund_of_an_item_is_refused | R13-a | tests/test_store.py |
| test_R13b_other_item_in_the_order_can_be_refunded | R13-b | tests/test_store.py |
| test_R14a_issued_refund_is_listed | R14-a | tests/test_store.py |
| test_R14b_issue_checks_every_rule_again | R14-b | tests/test_store.py |
| test_R14c_refused_refund_uses_no_number | R14-c | tests/test_store.py |
| test_R14d_checking_never_pays | R14-d | tests/test_store.py |
| test_R15a_ticket_with_order_is_listed | R15-a | tests/test_store.py |
| test_R15b_ticket_without_order_is_listed | R15-b | tests/test_store.py |
| test_R15c_summary_of_1_or_200_characters_is_accepted | R15-c | tests/test_store.py |
| test_R15d_summary_of_0_or_201_characters_is_refused | R15-d | tests/test_store.py |
| test_R15e_unknown_order_is_refused | R15-e | tests/test_store.py |
| test_R15f_summary_of_only_spaces_is_refused | R15-f | tests/test_store.py |
| test_R15g_empty_order_id_means_no_order | R15-g | tests/test_store.py |
| test_R15h_personal_data_in_summary_is_hidden | R15-h | tests/test_store.py |
| test_R16a_every_category_and_priority_is_accepted | R16-a | tests/test_store.py |
| test_R16b_unknown_category_is_refused | R16-b | tests/test_store.py |
| test_R16c_unknown_priority_is_refused | R16-c | tests/test_store.py |
| test_R16d_capitals_are_refused | R16-d | tests/test_store.py |
| test_R17a_ticket_numbers_go_up | R17-a | tests/test_store.py |
| test_R17b_refused_ticket_uses_no_number | R17-b | tests/test_store.py |
| test_R18a_new_store_is_empty | R18-a | tests/test_store.py |
| test_R18b_stores_do_not_share_data | R18-b | tests/test_store.py |
| test_R18c_each_store_has_its_own_numbers | R18-c | tests/test_store.py |

Extra tests for the edge cases (spec section 5) and the contract (TECH-REQUIREMENTS section 4):

| Test name | Checks | Test file |
|---|---|---|
| test_R1_spaces_around_the_id_are_ignored | " QB-1001 " gives QB-1001 | tests/test_store.py |
| test_R5_card_with_phone_digits_is_one_card | 4111103001234567 becomes one `[CARD]` | tests/test_store.py |
| test_R6_spaces_around_the_search_are_ignored | " milk " finds F-102 | tests/test_store.py |
| test_R6_tea_also_finds_steam_iron | "tea" finds G-204 and E-402 | tests/test_store.py |
| test_R7_refund_for_unknown_order_is_refused | QB-9999 and "hello": amount 0, order not found | tests/test_store.py |
| test_R8_spaces_around_sku_and_reason_are_ignored | " F-102 " and " damaged " give 520 | tests/test_store.py |
| test_R10_order_note_cannot_change_the_rules | QB-1021: note is shown, G-205 as not_working is refused | tests/test_store.py |
| test_R11_default_date_comes_from_settings | `today=None` uses `STORE_TODAY`, set inside the test | tests/test_store.py |
| test_R18_changing_a_result_does_not_change_the_store | editing a returned order or list changes nothing in the store | tests/test_store.py |

Total: 65 criterion tests and 9 extra tests.

## 7. Risks
- **Hiding too much or too little.** Order IDs, dates, prices and SKUs must stay the same. R5-e and the card test would show this.
- **Off by one day.** The delivery day is day 0. R11-a to R11-e test both sides of each limit.
- **A second copy of the money rules.** If `issue_refund` had its own checks, they could drift apart. It must call `check_refund`; R14-b tests this.
- **Shared data between stores.** A returned dict or list could let a caller change the store. Return copies; R18-b and the last extra test check it.
- **The wrong price.** A product's price can change after an order. Always use the price in the order.
- **Data folder not found.** `"data"` is relative, so run commands from the project's top folder.
- **Changing the given files.** Before the pull request, check that git shows no change in `data/`.
