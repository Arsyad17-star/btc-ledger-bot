# btc-ledger-breakout-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/{owner}/{repo}/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/{owner}/{repo}/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

<!-- CATATAN: ganti {owner}/{repo} pada dua badge rank/reward di atas dengan
owner dan nama repo GitHub yang sebenarnya setelah repo dibuat, sebelum submit. -->

Volatility Adjusted Breakout bot for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty, $50 in USDC. The bot starts with 1.0 BTC of paper money and trades ETH, SOL, and RAY against BTC on 15-minute candles, scored on Final BTC × (1 − Worst Drawdown). See STRATEGY.md for the full strategy, evaluation results, and the honest limitations.

Verified with the official grader (`grade-local`, dev window 1–4 Dec 2026): **score 1.0566 BTC** (final 1.0786 BTC, worst drawdown 2.04%, 2 trades, 0 rejected decisions), deterministic across re-runs.

## Run it

```sh
python3 main.py
```

The bot speaks the `agent-fun/btc-ledger/v1` line protocol on stdin/stdout: one JSON candle line in, exactly one JSON decision line out (`{"action":"hold"}` or `{"action":"buy"|"sell","pct":N}`, N 20–100). Python 3.13 standard library only, no network, deterministic.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
