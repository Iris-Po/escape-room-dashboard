# Model decisions A1–A12

These are the implementation decisions agreed with the team in the design review: answers A1–A12.
`Simulation_Group18.py` cites them by number in docstrings and comments, for example "(A4)".

| # | Decision |
|---|---|
| A1 | A request is assigned only to a free room of exactly its preferred difficulty that fits its size; random choice among several; otherwise rejected. |
| A2 | "Check shift end" runs the task allocation also after an operator (or the evening crew) leaves. |
| A3 | In "execute hint request", after interrupting a room prep and starting the hint, the task allocation runs so other idle operators can pick up the interrupted room. |
| A4 | Q_P is kept in order of task creation: each room stores `prep_requested_at` (set at game end); an interrupted room returns to its original position. |
| A5 | After a room-prep end, the game starts for the group with r_g = r and G_g = 3 (earliest T_book if several); if none, nothing starts. |
| A6 | Operators per shift (Table 5): d in {1..4} -> 2; d = 5 morning -> 2; otherwise 3. |
| A7 | New operator objects (each with its own Q_H) are created at every shift start. |
| A8 | The 17:00 / 22:30 thresholds in "check shift end", U_B and U_P use the operator's shift day (stored at shift start), not floor(T_now/1440)+1. |
| A9 | Evening operators may brief after 22:30 while Q_B is non-empty (no 22:30 cut-off in U_B for the evening shift); the evening leave condition also requires Q_B to be empty. Morning operators get no new briefings or preps from 17:00. |
| A10 | AT_h = (#days) x 60 for h = 10..21 and (#days) x 30 for h = 22 (22:00-22:30). |
| A11 | Priority = event code, then insertion order. Guard: if a room prep is interrupted when its remaining time is <= 0, the prep is treated as finished. |
| A12 | The main loop runs until the calendar is empty; we assert no event occurs after T_max + 1440. |

Also:
- the diagram flags `new` / `finished` are function parameters;
- Q_B is FIFO by arrival.
