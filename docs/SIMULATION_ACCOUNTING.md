# Simulation accounting

Use one ReservationBook per simulated account. Supply a trusted UTC snapshot and feed all engines in account time order. The book serializes each quote, processing existing exits before entries for that engine. Order IDs remain unique. Use fill(order_id, now, price) in place of transition(order_id, "filled"). Terminal orders leave the active engine lists.

Market orders use the next executable quote or cancel. Limits can improve on their requested price. Configure max_spread in price units. If omitted, the cost and gap reserve divided by account-currency units sets the spread cap. Set round_trip_cost in account currency, default zero. Reserve at least this fee. It is charged once at settlement. Stops use the executable quote through gaps. Targets cap favorable improvement. Optional trailing_distance and breakeven_after are absolute price distances. Break-even is the entry price before fees. Tighter stops apply on subsequent quotes. Original risk stays reserved until exit.

A stale snapshot blocks new risk, including pending fills. Existing exits remain active. Settlement updates realized equity and free margin without refreshing external observation time. Automatic day rollover and live account feeds are absent. Do not recreate a book to bypass a halt or stale data.

Limitations include no persistent recovery, liquidity queues, partial fills, dynamic margin conversion or independent verification of evidence IDs. This is a simulation path only.

## Account marks and reconciliation

Read book.snapshot for the realized ledger and book.marked_snapshot for the governor's view. Long positions use bid and shorts use ask. Net marks include the configured round-trip cost. The open risk reserve changes by net P&L so the original stop budget remains intact. Unrealized gains do not increase available margin. The marked equity high-water mark feeds drawdown checks. Settlement replaces the open mark with realized net P&L once.

To renew a simulated account, configure ReservationBook(snapshot, limits, account_source=reader). At an ordered replay boundary call book.reconcile(now). The trusted reader must supply an independently maintained, immutable Snapshot matching the realized ledger including active reservations and cash peak, with a strictly newer UTC observation through the latest event and no later than now. Source failures or mismatches latch a halt. New positions still require fresh independent marks for every open position. A quote cannot renew account freshness. The reader is a trust boundary supplied by the simulator. Do not derive observations by changing timestamps on cached state.

The book remains process-local. Marks use fixed currency conversion, margin and cost inputs. No broker session or account credentials are needed.
