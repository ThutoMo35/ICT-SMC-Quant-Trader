# Simulation accounting

Use one ReservationBook per simulated account. Supply a trusted UTC snapshot and feed all engines in account time order. The book serializes each quote, processing existing exits before entries for that engine. Order IDs remain unique. Use fill(order_id, now, price) in place of transition(order_id, "filled"). Terminal orders leave the active engine lists.

Market orders use the next executable quote or cancel. Limits can improve on their requested price. Configure max_spread in price units. If omitted, the cost and gap reserve divided by account-currency units sets the spread cap. Set round_trip_cost in account currency, default zero. Reserve at least this fee. It is charged once at settlement. Stops use the executable quote through gaps. Targets cap favorable improvement. Optional trailing_distance and breakeven_after are absolute price distances. Break-even is the entry price before fees. Tighter stops apply on subsequent quotes. Original risk stays reserved until exit.

A stale snapshot blocks new risk, including pending fills. Existing exits remain active. Settlement updates realized equity and free margin without refreshing external observation time. There is no trusted continuous refresh or day rollover yet. Do not recreate a book to bypass a halt or stale data.

Limitations include no persistent recovery, unrealized portfolio marks, liquidity queues, partial fills, dynamic margin conversion or independent verification of evidence IDs. This is a simulation path only.
