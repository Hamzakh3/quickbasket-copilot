# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

Before task 1, the "Proposed" answers in section 7 of the spec must be confirmed, the spec status must be Checked, and the spec, plan and tasks must be committed. Do one task, commit it, then stop. Test names are in section 6 of the plan. "Extra" means the last table there. "New tests" means the tests of this feature. The older tests must always stay green.

### Writing and counting the log
- [x] 1 (L1, L2, L3, L4): Write the tests L1-b, L1-c, L1-d, L3-e, L4-a, L4-b, L4-e, L4-f and L4-h, and the extra tests for a line without a chat and for the 200-character cut | Files: tests/test_logs.py | Done when: the 11 tests fail because `log_event` does not exist yet
- [x] 2 (L1, L2, L3, L4): Build `log_event`, with the 4 hiding steps of the plan in that order | Files: copilot/logs.py | Done when: the 11 tests from task 1 pass
- [x] 3 (L7): Write the tests L7-a and L7-c, and the extra tests for `auto` and for broken lines | Files: tests/test_logs.py | Done when: the 4 new tests fail because `summarize_logs` does not exist yet
- [x] 4 (L7): Build `read_events` and `summarize_logs` | Files: copilot/logs.py | Done when: all 15 new tests so far pass

### The agent and staff approval
- [x] 5 (R28): Write the extra test for a fake model that fails, see it fail, then add scripted errors to the fake model | Files: tests/test_setup.py, tests/fakes.py | Done when: the new test passes and the older setup tests are still green
- [x] 6 (R24): Write the tests R24-a to R24-j and the extra test for a bad tool input | Files: tests/test_agent.py | Done when: the 11 new tests fail because `build_agent` does not exist yet
- [x] 7 (G8, R14): Write the tests G8-a to G8-h and the extra test for the order note | Files: tests/test_agent.py | Done when: the 9 new tests fail because `build_agent` does not exist yet
- [x] 8 (R24, G8): Build `TOOL_NAMES`, the 5 tools and `build_agent`, with the approval pause from the start | Files: copilot/agent.py | Done when: the 20 tests from tasks 6 and 7 pass (36 new tests so far)
- [x] 9 (R13, R25, R26, R29): Write the tests R25-a, R25-b, R26-a to R26-d and R29-c, and the extra tests for two agents and for the same item approved twice | Files: tests/test_agent.py | Done when: the 9 new tests run, and R25-a, R25-b and the "approved twice" test fail. The other 6 already pass
- [x] 10 (R25): Write the instructions: all of `data/policies.md` and the 5 behaviours | Files: copilot/agent.py | Done when: R25-a and R25-b pass
- [x] 11 (R13, R14, R17): Add the lock to `issue_refund` and `create_ticket`, one for each store, with no rule changes | Files: copilot/store.py | Done when: the "approved twice" test and all tests in tests/test_store.py pass (45 new tests so far)

### When something breaks
- [x] 12 (R28): Write the tests R28-a to R28-d and the extra test for a broken create_ticket | Files: tests/test_agent.py | Done when: the 5 new tests fail because the error stops the chat
- [x] 13 (R28): Add `ToolErrorMiddleware` with our `on_error`, and `ModelErrorMiddleware` with the fixed reply | Files: copilot/agent.py | Done when: all 50 new tests so far pass

### Logging every chat
- [x] 14 (L1, L2, L4, L5): Write the tests L1-a, L2-a, L2-b, L4-c, L4-g, L5-a, L5-b and L5-c, and the extra tests for a log that cannot be written and for a bad tool input | Files: tests/test_logs.py | Done when: the 10 new tests fail because the agent does not log yet
- [x] 15 (L1, L2, L4, L5): Build `try_log_event` and `LogMiddleware` (`message_in`, `message_out`, `tool_call`) | Files: copilot/logs.py, copilot/agent.py | Done when: all 60 new tests so far pass
- [ ] 16 (L3, L4, L6, L7): Write the tests L3-a to L3-d, L4-d, L4-i, L6-a to L6-c, L7-b and L7-d | Files: tests/test_logs.py | Done when: the 11 new tests fail because there are no `approval` and `error` lines yet
- [ ] 17 (L3, L4, L6): Log the `approval` line in `ApprovalMiddleware`, and the `error` line for a broken tool and a failed model | Files: copilot/agent.py | Done when: all 71 new tests so far pass

### The terminal
- [ ] 18 (R27, R28, R29): Write the tests R27-a to R27-f, R29-a and R29-b, and the extra test for any other error | Files: tests/test_agent.py | Done when: the 9 new tests fail because `copilot/cli.py` does not exist yet
- [ ] 19 (R27, G8): Write the tests R27-g and G8-i, and the extra tests for other answers and for closing the program | Files: tests/test_agent.py | Done when: the 4 new tests fail because `copilot/cli.py` does not exist yet
- [ ] 20 (R27, R28, R29): Build the `chat` command: the loop, `new`, `exit`, the tool lines, the final reply, the message for a missing setting and the fixed reply for any other error | Files: copilot/cli.py | Done when: the 9 tests from task 18 pass
- [ ] 21 (R27, G8): Add the approval screen to the chat | Files: copilot/cli.py | Done when: all 84 new tests so far pass
- [ ] 22 (L8): Write the tests L8-a to L8-d and the extra test for zero or a negative number | Files: tests/test_logs.py | Done when: the 5 new tests fail because the `logs` command does not exist yet
- [ ] 23 (L8): Build `format_event` and the `logs` command, with and without `--last` | Files: copilot/logs.py, copilot/cli.py | Done when: all 89 new tests pass

### Before the pull request
- [ ] 24 (R25): Do the checks R25-c to R25-h by hand with the real AI, each in a new chat, and fill in the table below. If one fails, improve the instructions and do that check again | Files: specs/02-agent-logs/tasks.md (and copilot/agent.py if needed) | Done when: all 6 checks say "pass" with the date
- [ ] Last (R24 to R29, G8, L1 to L8): run `uv run pytest`, check that git shows no change in `data/` and no file from `logs/`, set the spec status to Done | Files: specs/02-agent-logs/spec.md, specs/02-agent-logs/tasks.md | Done when: all tests are green, also the older ones, and `data/` is unchanged

Results of task 24:

| Check | Result | Date | First tool used, and the reply in a few words |
|---|---|---|---|
| check_R25c_english_reply_uses_get_order | | | |
| check_R25d_roman_urdu_reply | | | |
| check_R25e_urdu_reply | | | |
| check_R25f_refund_is_checked_before_it_is_promised | | | |
| check_R25g_other_topics_are_not_answered | | | |
| check_R25h_cancelling_becomes_a_ticket | | | |
