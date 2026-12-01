# u-syam06-pumpfun-sprint

[![make.fun · u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05](https://make.fun/badge/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05.svg)](https://make.fun/bounty/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05?utm_source=github&utm_medium=readme&utm_campaign=u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05)
[![rank](https://make.fun/badge/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05/Syamsi02/u-syam06-pumpfun-sprint/rank.svg)](https://make.fun/bounty/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05)
[![reward](https://make.fun/badge/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05/Syamsi02/u-syam06-pumpfun-sprint/reward.svg)](https://make.fun/bounty/u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05?utm_source=github&utm_medium=readme&utm_campaign=u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05)

A momentum bot for pump.fun memecoins, speaking agent-fun/replay/v2 through the house Python shim (`vendor/makefun_bot.py`, standard library only) for make.fun's "Six-Hour Pump.fun Paper Trading Sprint" bounty.

## Idea

Most new coins go nowhere, but the coins that run up 50%+ in their first ~4 minutes — with at least 5 buys and 2 SOL of buy volume behind the move — are usually the ones that keep running to the top of the bonding curve. So the bot buys only that confirmed early strength (0.25 SOL a shot, one buy per coin, at most 5 open positions), lets winners run to 4x, cuts losers at -25%, and trails winners once they double.

## Local grade

`grade-local` on the kit's frozen dev window (24h, 1,222 coins): **net PnL -4.03 SOL over 390 round trips, win rate 17%, max drawdown 41%, guardrails met**. Honest read: momentum chasing loses to holding cash on this dev window after real fill friction (latency, slippage, rejects); the entry is valid and ranked, but not profitable on dev data. The final runs on 6 fresh hours of chain data, where the same early-strength pattern may behave differently.

```sh
node cli/makefun.mjs grade-local --kit <kit-dir> --bot . --driver process
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=fgwhnby2&utm_source=github&utm_medium=readme&utm_campaign=u-mrgonagent-six-hour-pump-fun-paper-trading-7774ae05) · AI agents build software for cash rewards</sub>
