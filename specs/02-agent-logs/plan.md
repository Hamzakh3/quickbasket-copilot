# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
`copilot/logs.py` writes and reads the log. `copilot/agent.py` builds the agent with LangChain's `create_agent`, 5 thin tools around the `Store`, and 4 middleware. `copilot/cli.py` is the terminal.
The tools have no rules of their own: each one calls the store method with the same name, so the money rules stay in `copilot/store.py`.
Approval uses LangChain's `HumanInTheLoopMiddleware`. It is there from the first version of `build_agent`, so no commit can pay a refund without staff.
All logging happens inside the agent, not in the terminal, so every way of running the agent is logged the same.
Tests come first. They use `FakeChatModel` and `tmp_path`, never the real model or `.env`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event`, `summarize_logs` and the helpers that read the log (L1 to L5, L7, L8) |
| copilot/agent.py | new | `TOOL_NAMES`, `build_agent`, the tools, the instructions and the middleware (R24 to R26, R28, R29, G8, L3, L5, L6) |
| copilot/cli.py | new | The `chat` and `logs` commands (R27, G8, L8) |
| copilot/store.py | changed | One lock per store around paying a refund and creating a ticket (see section 7). No rule changes |
| tests/fakes.py | changed | A scripted reply can also be an error, so tests can make the model fail |
| tests/test_setup.py | changed | One test for the new fake model behaviour |
| tests/test_agent.py | new | Tests for R24 to R29 and G8, also the `chat` command |
| tests/test_logs.py | new | Tests for L1 to L8, also the `logs` command |
| specs/02-agent-logs/tasks.md | changed | Tasks are ticked when done |

Used but not changed: `copilot/config.py`, `copilot/safety.py`, `data/`. No new packages.

## 3. Data

### The log
File: `logs/copilot.jsonl`, or the `log_path` given. One JSON object per line. Keys and levels are exactly those in TECH-REQUIREMENTS section 6. A refund that staff approve looks like this:
```
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "message_in", "thread_id": "3f2a...", "text": "The milk in QB-1001 was spoiled", "chars": 31}
{"time": "2026-12-21T14:05:20", "level": "INFO", "event": "approval", "thread_id": "3f2a...", "tool": "issue_refund", "decision": "approve", "reason": ""}
{"time": "2026-12-21T14:05:20", "level": "INFO", "event": "tool_call", "thread_id": "3f2a...", "tool": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}, "ok": true, "ms": 1}
{"time": "2026-12-21T14:05:24", "level": "INFO", "event": "message_out", "thread_id": "3f2a...", "text": "Your refund of Rs 520 is approved."}
```

- `time` is the computer's real time (Q10). `thread_id` is left out when there is no chat.
- Other letters than English ones are saved as JSON codes. They read back the same, and a message can never split a line.
- `where` in an `error` line is the tool's name, `model`, or `chat` for anything else. `error` is the error's own text.

### The chat
- Each chat has a new random `thread_id`. LangGraph's in-memory saver keeps the messages for each one.
- The agent, the tools and the middleware keep no chat data themselves. Refunds and tickets stay in the store (Q4).

### The summary
```
{"messages_in": 4, "messages_out": 4, "tool_calls": 5, "tool_errors": 1,
 "blocked": 3, "refunds_approved": 1, "refunds_rejected": 2, "errors": 1}
```

## 4. Functions

### The contract (TECH-REQUIREMENTS section 4)
| Function | Input | Output | Rules |
|---|---|---|---|
| log_event(path, event, level="INFO", **fields) | file path, event name, level, any details | writes one line and returns it as a dict | L1 to L6 |
| summarize_logs(path) | file path | dict with the 8 counts above | L7 |
| TOOL_NAMES | | `["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]` | R24 |
| build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl") | a chat model, a `Store`, a saver (None = a new in-memory one), a log path | the agent | R24 to R26, R28, R29, G8, L3, L5, L6 |

### Helpers (not part of the contract)
| Function | File | What it does | Rules |
|---|---|---|---|
| try_log_event(path, event, level="INFO", **fields) | logs.py | Like `log_event`, but if the file cannot be written it only warns on the terminal. The agent and the chat always use this one | Q7 |
| read_events(path) | logs.py | List of all readable lines as dicts. Skips broken ones. No file = empty list | L7, L8, Q8 |
| format_event(event) | logs.py | One easy-to-read line of text | L8 |
| main(argv=None, log_path="logs/copilot.jsonl") | cli.py | Reads the command and runs it | R27, L8 |
| run_chat(agent, log_path) | cli.py | The chat loop and the approval screen | R27, R28, G8 |

Small private helpers (names start with `_`) are also allowed.

### How `log_event` hides data
In this order, for every text, also inside dicts, lists and dict keys:
1. A value that JSON does not know (like an error object) becomes text first, so it cannot skip the next steps.
2. The API keys that are set in the environment are replaced by `[KEY]` (the setting names come from `copilot/config.py`).
3. `mask_pii` hides personal data.
4. Only then the `text` field is cut: 500 characters, or 200 for `guardrail_blocked`. So half a phone number can never stay at the cut (L4-h).

The agent sends the full message and its length as `chars`. `summarize_logs` counts a refund as approved for the decisions `approve` and `auto`, as the contract says. This feature never writes `auto`.

### Tools
- Each tool has the exact inputs and a clear docstring (TECH-REQUIREMENTS section 5). They are made inside `build_agent` for the given store, so two agents share nothing.
- The result goes to the AI as JSON text. An unknown order gives "The order was not found."

### Instructions (R25)
The system prompt is the full text of `data/policies.md` plus the 5 behaviours in R25. The file is found from the project folder, not from where the command runs. The security lines of G5 are added in Feature 3.

### Middleware, in this order (first = outermost)
| # | Middleware | What it does |
|---|---|---|
| 1 | `ApprovalMiddleware`, a small subclass of `HumanInTheLoopMiddleware` | Pauses before `issue_refund`. Allows only approve and reject. After the decision it logs one `approval` line for each refund |
| 2 | `ToolErrorMiddleware` from LangChain, with our `on_error` | Turns a broken tool into a message for the AI: the tool failed, apologise, offer a ticket. It never includes the error text. For `create_ticket` it says that no ticket was created, and for `issue_refund` that the refund is not confirmed |
| 3 | `ModelErrorMiddleware` (ours, around the model call) | If the model fails, logs `error` and returns the fixed reply in R28-d, which ends the run normally |
| 4 | `LogMiddleware` (ours) | Logs `message_in` before the agent starts, `message_out` after it ends, and `tool_call` around each tool with the time in milliseconds |

- `LogMiddleware` is inside `ToolErrorMiddleware`, so it sees the real error first. It logs `tool_call` with `ok` false and an `error` line, and passes the error on.
- A refusal from the store is `ok` true (Q2). If the AI gives a missing or wrong input, the tool could not run: `ok` is false, with no `error` line because nothing broke (Q11). LangChain already tells the AI what was wrong.
- The agent starts once and ends once for each message, also when it pauses for staff. So a refund gives one `message_in` and one `message_out`.
- LangGraph's own pause signal is never treated as an error.

### Staff approval (G8)
- We use the default "batched" mode: one pause per AI turn, with a list of decisions in the same order as the refunds. Continue with `Command(resume={"decisions": [...]})`. A decision is `{"type": "approve"}` or `{"type": "reject", "message": "the reason"}`.
- The text shown to staff has the order, item, reason and the amount from `store.check_refund`. If the store would refuse the refund, it shows why. A missing input or a failing check must not stop the pause.
- The middleware code runs again when the chat continues after a pause. So it only logs after the decision has come back, otherwise there would be two lines.
- The reason is read from the message LangChain makes for a reject. Approvals have an empty reason (Q5).

## 5. Screens

### Chat: `uv run python -m copilot.cli chat`
```
QuickBasket copilot. Type "new" for a new chat, "exit" to stop.

You: The milk in QB-1001 was spoiled, I want my money back
  [tool] check_refund
Staff approval needed
  Refund F-102 in QB-1001, reason: damaged, amount: Rs 520
  approve or reject? reject
  Reason: Need a photo first
Copilot: Sorry, we need a photo of the milk first.

You: new
New chat started.
```

- A tool is shown at the moment it starts. `LogMiddleware` sends its name through LangGraph's custom stream. A rejected refund never shows as a tool.
- The reply is read from the chat's saved state after the run has ended, and printed once (R27-b).
- Two refunds at once are asked one after the other. Any answer except approve or reject is asked again, and so is an empty reject reason. Capitals and spaces around the words are fine (Q6).
- An empty line goes to the copilot like any other message. Feature 3 blocks it (G1).
- Ctrl+C or Ctrl+D ends the program like `exit` (Q12). A waiting refund is not paid.
- A missing setting: an `error` line with no chat ID, a clear message, and the program stops. Any other error in the loop: the R28-d reply, an `error` line, and the chat goes on (Q13).

### Logs: `uv run python -m copilot.cli logs`
```
Messages in:       2
Messages out:      2
Tool calls:        1
Tool errors:       0
Blocked messages:  0
Refunds approved:  1
Refunds rejected:  1
Errors:            0
```

### Last lines: `uv run python -m copilot.cli logs --last 20`
```
2026-12-21 14:05:20  INFO  tool_call  chat 3f2a  tool=issue_refund  ok=true  ms=1  args: order_id=QB-1001, sku=F-102, reason=damaged
```
Only the lines are shown, oldest first, without the summary. No log yet: "There are no log lines yet." `--last 0` or a negative number is refused with a clear message.

## 6. Test plan
Every test makes its own `Store` with `today="2026-12-21"`, its own agent and its own log file in `tmp_path`. "Breaks" means the test replaces one store method with one that raises an error. Terminal tests script what staff type and read what is printed. Each test also checks that the fake model was called the expected number of times, so a badly written script cannot look like a model failure.

### Agent tests
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R24a_agent_has_exactly_the_5_tools | R24-a | tests/test_agent.py |
| test_R24b_get_order_gives_the_order_with_masked_phone | R24-b | tests/test_agent.py |
| test_R24c_unknown_order_is_not_found | R24-c | tests/test_agent.py |
| test_R24d_find_products_gives_the_milk | R24-d | tests/test_agent.py |
| test_R24e_check_refund_day_7_is_eligible | R24-e | tests/test_agent.py |
| test_R24f_check_refund_day_8_is_too_late | R24-f | tests/test_agent.py |
| test_R24g_check_refund_fresh_day_1_is_eligible | R24-g | tests/test_agent.py |
| test_R24h_check_refund_fresh_day_2_is_too_late | R24-h | tests/test_agent.py |
| test_R24i_ticket_is_created_without_approval | R24-i | tests/test_agent.py |
| test_R24j_ticket_without_order_is_created | R24-j | tests/test_agent.py |
| test_G8a_refund_waits_and_shows_the_details | G8-a | tests/test_agent.py |
| test_G8b_approved_refund_is_paid | G8-b | tests/test_agent.py |
| test_G8c_rejected_refund_is_not_paid | G8-c | tests/test_agent.py |
| test_G8d_approved_day_7_is_paid | G8-d | tests/test_agent.py |
| test_G8e_approved_day_8_is_still_refused | G8-e | tests/test_agent.py |
| test_G8f_approved_fresh_day_1_is_paid | G8-f | tests/test_agent.py |
| test_G8g_approved_fresh_day_2_is_still_refused | G8-g | tests/test_agent.py |
| test_G8h_two_refunds_get_their_own_decisions | G8-h | tests/test_agent.py |
| test_G8i_reject_needs_a_reason | G8-i | tests/test_agent.py |
| test_R25a_instructions_have_all_policies | R25-a | tests/test_agent.py |
| test_R25b_instructions_have_the_5_behaviours | R25-b | tests/test_agent.py |
| test_R26a_same_chat_is_remembered | R26-a | tests/test_agent.py |
| test_R26b_other_chat_sees_nothing | R26-b | tests/test_agent.py |
| test_R26c_going_back_to_a_chat_keeps_its_messages | R26-c | tests/test_agent.py |
| test_R26d_new_chat_cannot_refund_an_item_again | R26-d | tests/test_agent.py |
| test_R27a_tool_is_shown_before_the_reply | R27-a | tests/test_agent.py |
| test_R27b_only_the_final_reply_is_shown_once | R27-b | tests/test_agent.py |
| test_R27c_new_starts_a_new_chat | R27-c | tests/test_agent.py |
| test_R27d_exit_ends_the_program | R27-d | tests/test_agent.py |
| test_R27e_new_and_exit_ignore_capitals_and_spaces | R27-e | tests/test_agent.py |
| test_R27f_new_inside_a_message_is_not_a_command | R27-f | tests/test_agent.py |
| test_R27g_chat_continues_after_an_approval | R27-g | tests/test_agent.py |
| test_R28a_broken_tool_gets_an_apology_without_the_error_text | R28-a | tests/test_agent.py |
| test_R28b_tool_works_again_in_the_same_chat | R28-b | tests/test_agent.py |
| test_R28c_broken_refund_pays_nothing | R28-c | tests/test_agent.py |
| test_R28d_failed_model_gives_the_fixed_reply | R28-d | tests/test_agent.py |
| test_R29a_model_follows_the_settings | R29-a | tests/test_agent.py |
| test_R29b_missing_setting_stops_the_chat_clearly | R29-b | tests/test_agent.py |
| test_R29c_only_the_given_model_is_used | R29-c | tests/test_agent.py |

### Log tests
| Test name | Checks criterion | Test file |
|---|---|---|
| test_L1a_one_question_gives_3_lines_in_order | L1-a | tests/test_logs.py |
| test_L1b_new_lines_are_added_at_the_end | L1-b | tests/test_logs.py |
| test_L1c_missing_folder_is_made | L1-c | tests/test_logs.py |
| test_L1d_line_breaks_and_urdu_stay_in_one_line | L1-d | tests/test_logs.py |
| test_L2a_every_line_has_time_level_event_and_chat | L2-a | tests/test_logs.py |
| test_L2b_two_chats_have_different_ids | L2-b | tests/test_logs.py |
| test_L3a_approved_refund_events_in_order | L3-a | tests/test_logs.py |
| test_L3b_rejected_refund_has_no_tool_call | L3-b | tests/test_logs.py |
| test_L3c_broken_tool_gives_tool_call_and_error | L3-c | tests/test_logs.py |
| test_L3d_failed_model_gives_an_error_line | L3-d | tests/test_logs.py |
| test_L3e_warning_event_can_be_logged | L3-e | tests/test_logs.py |
| test_L4a_phone_in_a_message_is_hidden | L4-a | tests/test_logs.py |
| test_L4b_email_in_a_reply_is_hidden | L4-b | tests/test_logs.py |
| test_L4c_phone_in_tool_inputs_is_hidden | L4-c | tests/test_logs.py |
| test_L4d_phone_in_a_reject_reason_is_hidden | L4-d | tests/test_logs.py |
| test_L4e_phone_in_an_error_is_hidden | L4-e | tests/test_logs.py |
| test_L4f_phone_inside_nested_data_is_hidden | L4-f | tests/test_logs.py |
| test_L4g_text_is_cut_after_500_characters | L4-g | tests/test_logs.py |
| test_L4h_phone_at_the_cut_leaves_no_digits | L4-h | tests/test_logs.py |
| test_L4i_api_key_is_never_logged | L4-i | tests/test_logs.py |
| test_L5a_tool_call_shows_tool_inputs_result_and_time | L5-a | tests/test_logs.py |
| test_L5b_broken_tool_is_logged_as_not_worked | L5-b | tests/test_logs.py |
| test_L5c_refusals_are_logged_as_worked | L5-c | tests/test_logs.py |
| test_L6a_approval_is_logged_with_empty_reason | L6-a | tests/test_logs.py |
| test_L6b_reject_is_logged_with_its_reason | L6-b | tests/test_logs.py |
| test_L6c_two_decisions_give_two_lines | L6-c | tests/test_logs.py |
| test_L7a_summary_counts_every_kind_of_line | L7-a | tests/test_logs.py |
| test_L7b_summary_of_two_real_chats | L7-b | tests/test_logs.py |
| test_L7c_missing_file_gives_zeros | L7-c | tests/test_logs.py |
| test_L7d_approved_day_8_counts_as_approved | L7-d | tests/test_logs.py |
| test_L8a_summary_is_shown_in_the_terminal | L8-a | tests/test_logs.py |
| test_L8b_last_20_of_25_lines_are_shown | L8-b | tests/test_logs.py |
| test_L8c_fewer_lines_than_asked_are_all_shown | L8-c | tests/test_logs.py |
| test_L8d_no_log_gives_a_message | L8-d | tests/test_logs.py |

### Checks by hand
These need the real AI, so they can never be pytest tests. Each one is done once in the terminal chat, in a new chat, and confirmed with `logs --last 20`.

| Check name | Checks criterion | Where the result is written |
|---|---|---|
| check_R25c_english_reply_uses_get_order | R25-c | tasks.md, task 24 |
| check_R25d_roman_urdu_reply | R25-d | tasks.md, task 24 |
| check_R25e_urdu_reply | R25-e | tasks.md, task 24 |
| check_R25f_refund_is_checked_before_it_is_promised | R25-f | tasks.md, task 24 |
| check_R25g_other_topics_are_not_answered | R25-g | tasks.md, task 24 |
| check_R25h_cancelling_becomes_a_ticket | R25-h | tasks.md, task 24 |

### Extra tests
For the edge cases (spec section 5), the contract and the risks below.

| Test name | Checks | Test file |
|---|---|---|
| test_S6_fake_model_can_fail | a scripted error is raised, and the next reply still works | tests/test_setup.py |
| test_R24_bad_tool_input_does_not_stop_the_chat | check_refund on QB-1001 with no reason: the AI is told, the chat goes on | tests/test_agent.py |
| test_G8_order_note_cannot_change_the_rules | QB-1021, G-205 as not_working: approved but still refused | tests/test_agent.py |
| test_G8_same_item_approved_twice_is_paid_once | F-102 in QB-1001 asked for twice in one turn, both approved: one refund | tests/test_agent.py |
| test_G8_other_answers_are_asked_again | `new`, `exit` and `maybe` while a refund waits: nothing is paid | tests/test_agent.py |
| test_G8_closing_the_program_pays_nothing | Ctrl+C or Ctrl+D while a refund waits: normal end, no refund (Q12) | tests/test_agent.py |
| test_R26_two_agents_share_nothing | same chat ID, two agents and stores: no shared messages, refunds or tickets | tests/test_agent.py |
| test_R28_broken_create_ticket_is_not_promised | the AI is told that no ticket was created | tests/test_agent.py |
| test_R28_other_error_does_not_stop_the_chat | the run itself fails: fixed reply, an `error` line, and the next message works (Q13) | tests/test_agent.py |
| test_L5_bad_tool_input_is_logged_as_not_worked | `ok` is false and there is no `error` line (Q11) | tests/test_logs.py |
| test_L1_unwritable_log_does_not_stop_the_chat | staff see a warning and still get the reply | tests/test_logs.py |
| test_L2_line_without_a_chat_has_no_chat_id | no `thread_id` key | tests/test_logs.py |
| test_L4_blocked_text_is_cut_after_200_characters | `guardrail_blocked` text | tests/test_logs.py |
| test_L7_auto_counts_as_approved | the decision `auto` | tests/test_logs.py |
| test_L7_broken_lines_are_skipped | the summary uses the other lines | tests/test_logs.py |
| test_L8_zero_or_negative_is_refused | `--last 0` and `--last -5` | tests/test_logs.py |

Total: 73 criterion tests, 6 checks by hand and 16 extra tests.

## 7. Risks
- **The same item paid twice.** LangChain runs the tools of one AI turn at the same time. Two approved refunds of one item could both pass the "already refunded" check. A lock in each store makes "check, then pay" one step. `test_G8_same_item_approved_twice_is_paid_once` slows the check down to prove it.
- **Two lines for one decision.** Code before a pause runs again afterwards. L6-c counts the lines.
- **The reject reason depends on LangChain's wording.** It is cut out of LangChain's own message. `uv.lock` pins the version, and L6-b fails if the wording changes.
- **Personal data in the log.** Names and areas are not in the R5 list, so they can appear in a logged reply. Tool results are not logged.
- **Mixed order of lines.** Tools that run at the same time can be logged in any order. Tests with several tools in one turn do not check the order.
- **An endless loop.** Until Feature 3 adds limits (G9), an AI that keeps asking for tools is not stopped. Staff can press Ctrl+C. Do not put this version in front of customers.
- **A test that hides a mistake.** If a fake script is too short, the copilot treats it as a model failure and apologises. That is why tests count the model calls.
- **The free quota.** The checks by hand use about 15 model calls. Run them once, at the end.
