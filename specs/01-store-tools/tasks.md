# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

Before task 1, the spec, plan and tasks must be committed. Do one task, commit it, then stop. Test names are in section 6 of the plan. "Extra" means the second table there.

- [x] 1 (R5): Write the tests R5-a to R5-f and the extra card test | Files: tests/test_store.py | Done when: the 7 tests fail because `mask_pii` does not exist yet
- [x] 2 (R5): Build `mask_pii` | Files: copilot/safety.py | Done when: the 7 tests from task 1 pass
- [x] 3 (R1): Write the tests R1-a to R1-c and the extra test for spaces around an ID | Files: tests/test_store.py | Done when: the 4 new tests fail because `normalize_order_id` does not exist yet
- [x] 4 (R1): Build `normalize_order_id` | Files: copilot/store.py | Done when: all 11 tests so far pass
- [x] 5 (R2, R3, R4): Write the tests R2-a to R2-d, R3-a and R4-a to R4-c | Files: tests/test_store.py | Done when: the 8 new tests fail because `Store` does not exist yet
- [x] 6 (R2, R3, R4): Build `Store` (read the data files, keep the date) and `get_order` | Files: copilot/store.py | Done when: all 19 tests so far pass
- [x] 7 (R6): Write the tests R6-a to R6-e and the 2 extra search tests | Files: tests/test_store.py | Done when: the 7 new tests fail because `find_products` does not exist yet
- [x] 8 (R6): Build `find_products` | Files: copilot/store.py | Done when: all 26 tests so far pass
- [x] 9 (R7, R8, R9, R12): Write the tests R7-a to R9-b, R12-a and R12-b, and the extra tests for an unknown order and for spaces around the SKU and reason | Files: tests/test_store.py | Done when: the 10 new tests fail because `check_refund` does not exist yet
- [x] 10 (R7, R8, R9, R12): Build `check_refund` with steps 1 to 4 of the plan and the amount | Files: copilot/store.py | Done when: all 36 tests so far pass
- [x] 11 (R10, R11): Write the tests R10-a to R10-d and R11-a to R11-h, and the extra tests for the order note and the default date | Files: tests/test_store.py | Done when: the 14 new tests run, and those that expect a refusal fail (R10-b, R10-c, R10-d, R11-b, R11-d, R11-f, R11-g, R11-h and both extra tests). The other 4 already pass
- [ ] 12 (R10, R11): Add steps 5 to 7 of the plan to `check_refund` (category, future delivery date, time limit) | Files: copilot/store.py | Done when: all 50 tests so far pass
- [x] 13 (R13, R14): Write the tests R13-a, R13-b and R14-a to R14-d | Files: tests/test_store.py | Done when: the 6 new tests fail because `issue_refund` and `list_refunds` do not exist yet
- [ ] 14 (R13, R14): Build `issue_refund` and `list_refunds`, and add step 8 (already refunded) to `check_refund` | Files: copilot/store.py | Done when: all 56 tests so far pass
- [x] 15 (R15): Write the tests R15-a to R15-h | Files: tests/test_store.py | Done when: the 8 new tests fail because `create_ticket` and `list_tickets` do not exist yet
- [x] 16 (R16, R17, R18): Write the tests R16-a to R16-d, R17-a, R17-b and R18-a to R18-c, and the extra test for changing a result | Files: tests/test_store.py | Done when: the 10 new tests fail because `create_ticket` and `list_tickets` do not exist yet
- [ ] 17 (R15, R16, R17, R18): Build `create_ticket` and `list_tickets` | Files: copilot/store.py | Done when: all 74 tests in tests/test_store.py pass
- [ ] Last (R1 to R18): run `uv run pytest`, check that git shows no change in `data/`, set the spec status to Done | Files: specs/01-store-tools/spec.md, specs/01-store-tools/tasks.md | Done when: all tests are green, also the setup tests, and `data/` is unchanged
