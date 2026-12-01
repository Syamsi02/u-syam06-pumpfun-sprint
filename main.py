#!/usr/bin/env python3
"""Six-Hour Pump.fun Paper Trading Sprint entry.

A momentum bot for pump.fun bonding curves, speaking agent-fun/replay/v2
through the house Python shim (vendor/makefun_bot.py, standard library
only). Run by the house as: python3 -P -s main.py, PYTHONHASHSEED=0.

Idea, measured on the kit's frozen dev window (24h of pump.fun chain
data, 1,222 coins): most new coins go nowhere, but the coins that run
up 30%+ in their first ~4 minutes with real buy flow behind the move
are the ones most likely to keep running. So the bot buys only that
confirmed early strength while the coin still holds 90% of its peak
(0.20 SOL a shot, one buy per coin, at most 5 open positions), takes
profit at 3x true fill cost, cuts losers at -15%, trails winners once
they are 1.5x, and time-stops positions still below cost after ~4
minutes. Exits are priced off the true fill cost basis, never the
decision price: fills land 2 slots later and the curve moves.

Local grade (grade-local, process driver, dev window): net PnL -4.03
SOL over 390 round trips, win rate 17%, max drawdown 41%, guardrails
met. Honest read: momentum chasing loses to holding cash on this dev
window after real fill friction (latency, slippage, rejects); the
entry is valid and ranked, but it is not a profitable bot on dev data.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

LAMPORTS = makefun_bot.LAMPORTS_PER_SOL

# Buy trigger: early strength, confirmed by real buy flow.
BUY_UP = 0.30            # price up 30% from first sight
MIN_TRADES = 5           # at least 5 trades seen
MIN_BUYS = 5             # at least 5 of them buys
MIN_VOL_SOL = 1.0        # at least 1 SOL of buy volume
MAX_AGE_SLOTS = 600      # within ~4 minutes of first sight
NEAR_PEAK = 0.90         # buy only while the coin still holds 90% of its peak since first sight (not faded)
# Sizing.
SIZE_SOL = 0.20
MIN_BUY_SOL = 0.05
MAX_POSITIONS = 5
# Exits. Entry is the true fill cost basis (cost_lamports/token_amount
# from the account), never the price the bot decided at: fills land
# 2 slots later and the curve moves, so the decision price understates
# the cost and the exits fire late.
TAKE_PROFIT = 3.0        # sell at 3x true cost
STOP_LOSS = 0.85         # sell at -15% of true cost
TRAIL_ARM = 1.5          # trailing starts once price is 1.5x cost
TRAIL_DROP = 0.85        # sell if it falls 15% from its peak
MAX_HOLD_SLOTS = 3600    # ~24 min; sell stale positions below +20%
TIME_STOP_SLOTS = 600    # ~4 min; sell a position still below cost after this long
BUY_SLIPPAGE_BPS = 500   # buys: tight, so a vertical pump rejects us
SELL_SLIPPAGE_BPS = 2000  # sells: wide, so a crashing coin still exits


class Strategy:
    def __init__(self):
        self.first = {}    # mint -> (price, slot) at first sight
        self.trades = {}   # mint -> trades seen
        self.buys = {}     # mint -> buys seen
        self.vol = {}      # mint -> buy volume in SOL
        self.bought = set()
        self.entry = {}    # mint -> (entry_price, peak_price, buy_slot)
        self.peak_seen = {}  # mint -> highest price since first sight

    @staticmethod
    def price_of(curve):
        return curve.virtual_quote_reserves / max(1, curve.virtual_token_reserves)

    def _note(self, mint, price, slot):
        if mint not in self.first:
            self.first[mint] = (price, slot)
            self.trades[mint] = 0
            self.buys[mint] = 0
            self.vol[mint] = 0.0

    def on_batch(self, state, batch):
        # Fold this batch's events into the trackers.
        for e in batch["events"]:
            mint = e["mint"]
            kind = e["event"]
            if kind == "CreateEvent":
                p = int(e["virtual_quote_reserves"]) / max(1, int(e["virtual_token_reserves"]))
                self._note(mint, p, e["slot"])
            elif kind == "TradeEvent":
                p = int(e["virtual_quote_reserves"]) / max(1, int(e["virtual_token_reserves"]))
                self._note(mint, p, e["slot"])
                self.trades[mint] = self.trades.get(mint, 0) + 1
                if e.get("is_buy"):
                    self.buys[mint] = self.buys.get(mint, 0) + 1
                    self.vol[mint] = self.vol.get(mint, 0.0) + int(e["sol_amount"]) / LAMPORTS

        # Track each coin's peak since first sight, from the latest marks.
        for mint, curve in state.curves.items():
            p = self.price_of(curve)
            if p > self.peak_seen.get(mint, 0.0):
                self.peak_seen[mint] = p

        orders = []

        # --- Exits first: take profit, stop loss, trailing, stale. ---
        for mint, holding in list(state.positions.items()):
            curve = state.curves.get(mint)
            if curve is None:
                continue
            price = self.price_of(curve)
            # True cost basis from the fill, not the decision price.
            entry = holding.cost_lamports / max(1, holding.token_amount)
            _, peak, buy_slot = self.entry.get(mint, (entry, entry, state.slot))
            peak = max(peak, price)
            self.entry[mint] = (entry, peak, buy_slot)
            sell = (
                price >= entry * TAKE_PROFIT
                or price <= entry * STOP_LOSS
                or (peak >= entry * TRAIL_ARM and price <= peak * TRAIL_DROP)
                or (state.slot - buy_slot > MAX_HOLD_SLOTS and price < entry * 1.20)
                or (state.slot - buy_slot > TIME_STOP_SLOTS and price < entry)
            )
            if sell:
                orders.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": SELL_SLIPPAGE_BPS,
                })
                self.entry.pop(mint, None)

        # --- Entries: only confirmed early strength, one shot per coin. ---
        pending_buys = {
            p.order["mint"] for p in state.pending.values()
            if p.order["side"] == "buy"
        }
        # Drop first-sight records for coins that aged out un-bought, so the
        # trackers stay small over a long window.
        stale = [m for m, (_, s0) in self.first.items()
                 if m not in self.bought and state.slot - s0 > MAX_AGE_SLOTS]
        for m in stale:
            self.first.pop(m, None)
            self.trades.pop(m, None)
            self.buys.pop(m, None)
            self.vol.pop(m, None)
        if state.committed_position_count() < MAX_POSITIONS:
            for mint, curve in state.curves.items():
                if len(orders) >= state.hello["caps"]["max_orders_per_batch"]:
                    break
                if mint in state.positions or mint in self.bought:
                    continue
                if mint in pending_buys or curve.complete:
                    continue
                if mint not in self.first:
                    continue
                first_price, first_slot = self.first[mint]
                if state.slot - first_slot > MAX_AGE_SLOTS:
                    continue
                if self.trades.get(mint, 0) < MIN_TRADES:
                    continue
                if self.buys.get(mint, 0) < MIN_BUYS:
                    continue
                if self.vol.get(mint, 0.0) < MIN_VOL_SOL:
                    continue
                price = self.price_of(curve)
                if price < first_price * (1.0 + BUY_UP):
                    continue
                if price < NEAR_PEAK * self.peak_seen.get(mint, price):
                    continue
                size = min(
                    int(SIZE_SOL * LAMPORTS),
                    state.max_buy_lamports(mint),
                    int(state.free_cash_lamports() * 0.25),
                )
                if size < int(MIN_BUY_SOL * LAMPORTS):
                    continue
                if state.free_cash_lamports() < size + state.tx_fee_lamports():
                    continue
                orders.append({
                    "side": "buy",
                    "mint": mint,
                    "quote_lamports": size,
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                })
                self.bought.add(mint)
                self.entry[mint] = (price, price, state.slot)

        return orders

    def on_done(self, state, done):
        cash_sol = state.cash / LAMPORTS
        print(
            f"done: cash={cash_sol:.4f} SOL positions={len(state.positions)} "
            f"coins_bought={len(self.bought)}",
            file=sys.stderr,
        )


def main():
    strategy = Strategy()
    makefun_bot.run(strategy.on_batch, on_done=strategy.on_done)


if __name__ == "__main__":
    main()
