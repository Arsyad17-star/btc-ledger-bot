#!/usr/bin/env python3
"""BTC Ledger bot — Volatility Adjusted Breakout (finalis M04, varian A).

Protokol: agent-fun/btc-ledger/v1 (make.fun). Membaca satu candle 15 menit per
baris di stdin, menjawab tepat satu keputusan per baris di stdout:
  {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
Harga dalam pBTC per unit (string integer); N integer 20-100 (% total holdings).

Strategi (diringkas; penjelasan lengkap di STRATEGY.md):
- Breakout Donchian: beli saat close menembus high 12 candle terakhir dengan
  gerak > 0,25x volatilitas (std log return 1-step, 12 candle). Ukuran 60% total
  holdings (vol rendah) atau 40% (vol tinggi). Maksimum satu posisi per aset.
- Keluar: stop-loss 5% dari harga entry (harga fill open). Selain itu posisi
  dibiarkan berjalan selama tren bertahan (tidak ada exit Donchian/EMA —
  pengujian menunjukkan exit dini merusak hasil).
- Cooldown 4 step setelah jual sebelum beli lagi pada aset yang sama.
- Fallback kelayakan hadiah: bila belum ada 1 filled trade sampai step 240,
  beli 20% pada aset momentum 24-step terbaik (tanpa ini, window datar = 0
  trade = tidak dapat hadiah meski skor 1,0).
- Pemanasan 48 step pertama: hanya hold (indikator belum stabil).

Kepatuhan harness (RULES.txt + ledger.ts):
- Semua uang integer pBTC eksak (tanpa float pada uang); harga sinyal memakai
  float hanya untuk indikator, tidak pernah untuk sizing.
- Order diisi di open candle berikutnya oleh harness; bot meniru ledger-nya
  sendiri (saldo BTC, posisi, order menunggu fill) agar sizing selalu dalam
  batas saldo dan tidak pernah ditolak insufficient_btc.
- Deterministik: tanpa waktu dinding, tanpa random, tanpa network, tanpa
  dependensi di luar standard library Python 3.13.
- Baris yang tidak dapat dibaca dijawab hold (tetap lockstep).
"""

import json
import math
import sys

PBTC_PER_BTC = 10 ** 12
QTY_PER_UNIT = 10 ** 12
STEP_MS = 15 * 60_000
UNIVERSE = ("ETH", "SOL", "RAY")

# Parameter strategi final (dipilih dari evaluasi out-of-sample; lihat STRATEGY.md).
WARMUP_STEPS = 48
DONCHIAN_WINDOW = 12
MULT = 0.25
STOP_PCT = 0.05
COOLDOWN = 4
FALLBACK_STEP = 240
FALLBACK_PCT = 20

HOLD = '{"action":"hold"}'


def after_fee(x):
    return (x * 9970) // 10000


def value(qty, price):
    return (qty * price) // QTY_PER_UNIT


class Mirror:
    """Cermin ledger bot: saldo BTC (pBTC int), posisi (1e-12 unit), order
    menunggu fill, latest close. Meniru LedgerEngine harness resmi."""

    def __init__(self):
        self.btc = PBTC_PER_BTC
        self.qty = {a: 0 for a in UNIVERSE}
        self.pending = {}
        self.latest = {}
        self.entry = {}
        self.last_t = None
        self.step = -1
        self.fills = 0

    def on_line(self, cd):
        asset, t = cd["asset"], cd["t"]
        if self.last_t is None or t > self.last_t:
            self.step += 1
            self.last_t = t
        p = self.pending.get(asset)
        if p is not None:
            side, amount, t_dec = p
            if t == t_dec + STEP_MS:
                if side == "buy":
                    q = (after_fee(amount) * QTY_PER_UNIT) // cd["o"]
                    if q > 0:
                        self.btc -= amount
                        self.qty[asset] += q
                        self.entry[asset] = cd["o"]
                        self.fills += 1
                else:
                    gross = value(amount, cd["o"])
                    self.btc += after_fee(gross)
                    self.qty[asset] -= amount
                    if self.qty[asset] == 0:
                        self.entry.pop(asset, None)
                    self.fills += 1
                del self.pending[asset]
            elif t > t_dec + STEP_MS:
                del self.pending[asset]
        self.latest[asset] = cd["c"]

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def available_btc(self):
        return self.btc - sum(
            amt for (s, amt, _) in self.pending.values() if s == "buy")

    def held(self, asset):
        return self.qty.get(asset, 0) > 0

    def buy(self, asset, spend):
        if asset in self.pending or self.held(asset):
            return HOLD
        spend = min(spend, self.available_btc())
        if spend <= 0:
            return HOLD
        e = self.equity()
        pct = (spend * 100) // e
        if pct < 20:
            return HOLD
        if pct > 100:
            pct = 100
        self.pending[asset] = ("buy", (e * pct) // 100, self.last_t)
        return '{"action":"buy","pct":%d}' % pct

    def sell(self, asset, pct=100):
        if asset in self.pending or not self.held(asset):
            return HOLD
        e = self.equity()
        want = (e * pct) // 100
        q = (want * QTY_PER_UNIT) // self.latest[asset]
        if q == 0:
            return HOLD
        left = self.qty[asset]
        self.pending[asset] = ("sell", q if q < left else left, self.last_t)
        return '{"action":"sell","pct":%d}' % pct


class Signals:
    """Histori close (float BTC/unit) + indikator: Donchian high, volatilitas
    (std log return), momentum. Semua memakai data masa lalu saja."""

    def __init__(self):
        self.closes = {a: [] for a in UNIVERSE}

    def update(self, cd):
        self.closes[cd["asset"]].append(cd["c"] / PBTC_PER_BTC)

    def donchian_high(self, asset, n):
        cs = self.closes[asset]
        if len(cs) < n:
            return None
        return max(cs[-n:])

    def vol(self, asset, n=12):
        cs = self.closes[asset]
        if len(cs) <= n:
            return None
        rs = [math.log(cs[i] / cs[i - 1]) for i in range(len(cs) - n, len(cs))]
        m = sum(rs) / len(rs)
        return math.sqrt(sum((r - m) ** 2 for r in rs) / len(rs))

    def momentum(self, asset, n):
        cs = self.closes[asset]
        if len(cs) <= n:
            return None
        return math.log(cs[-1] / cs[-1 - n])


class Bot:
    def __init__(self):
        self.mirror = Mirror()
        self.sig = Signals()
        self.last_sell_step = {a: -10 ** 9 for a in UNIVERSE}

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t = c.get("asset"), c.get("t")
        open_, close = c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        if asset not in UNIVERSE:
            # Harness tidak pernah mengirim aset di luar universe (BTC tidak
            # dikirim); abaikan baris asing tanpa mengacaukan state.
            return HOLD
        cd = {"asset": asset, "t": t, "o": int(open_), "c": int(close)}
        try:
            return self._decide(cd)
        except Exception:
            return HOLD

    def _decide(self, cd):
        self.mirror.on_line(cd)
        self.sig.update(cd)
        a = cd["asset"]
        if self.mirror.step < WARMUP_STEPS:
            return HOLD
        close = cd["c"] / PBTC_PER_BTC
        # Posisi terbuka: hanya stop-loss 5% dari harga entry.
        if self.mirror.held(a):
            entry = self.mirror.entry.get(a)
            if entry and cd["c"] < entry * (1 - STOP_PCT):
                d = self.mirror.sell(a, 100)
                if d != HOLD:
                    self.last_sell_step[a] = self.mirror.step
                return d
            return HOLD
        if a in self.mirror.pending:
            return HOLD
        if self.mirror.step - self.last_sell_step[a] < COOLDOWN:
            return HOLD
        # Entry breakout: close menembus high 12 candle + gerak > 0,25x vol.
        cs = self.sig.closes[a]
        vol = self.sig.vol(a, DONCHIAN_WINDOW)
        if len(cs) <= DONCHIAN_WINDOW or vol is None:
            return HOLD
        prev_hi = max(cs[-DONCHIAN_WINDOW - 1:-1])
        if close > prev_hi and (close / prev_hi - 1) > MULT * vol:
            frac = 0.6 if vol < 0.004 else 0.4
            return self.mirror.buy(a, int(self.mirror.equity() * frac))
        # Fallback kelayakan hadiah (lihat docstring modul).
        if self.mirror.step >= FALLBACK_STEP and self.mirror.fills == 0:
            moms = {x: self.sig.momentum(x, 24) for x in UNIVERSE}
            if all(v is not None for v in moms.values()):
                if max(moms, key=moms.get) == a:
                    return self.mirror.buy(
                        a, int(self.mirror.equity() * FALLBACK_PCT / 100))
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(bot.decide(line) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
