# STRATEGY.md — BTC Ledger Bot: Volatility Adjusted Breakout

## Ringkasan

Bot ini memperdagangkan ETH, SOL, dan RAY terhadap BTC pada candle 15 menit
(protokol `agent-fun/btc-ledger/v1`), dengan modal awal 1,0 BTC (uang kertas).
Strategi: **Volatility Adjusted Breakout** — hanya masuk pasar saat harga
menembus high 12 candle terakhir dengan gerak yang signifikan terhadap
volatilitas, dan keluar hanya pada stop-loss. Di luar momen breakout, bot
duduk di BTC (tunai). Tujuannya bukan memaksimalkan BTC akhir semata, melainkan
memaksimalkan skor resmi `Final BTC × (1 − Worst Drawdown)`: drawdown yang
dangkal sama pentingnya dengan return.

## Aturan keputusan (per baris candle)

Untuk setiap aset (ETH, SOL, RAY), pada setiap candle close:

1. **Pemanasan (48 step pertama):** hold. Indikator belum stabil.
2. **Bila sedang memegang aset:**
   - Jual 100% bila close < harga entry × (1 − 5%) — stop-loss dari harga
     fill open. Tidak ada exit lain: tidak ada exit Donchian, tidak ada exit
     EMA, tidak ada trailing stop ketat. Pengujian menunjukkan exit dini
     (Donchian-low, EMA flip, trailing 1–2%) memotong winner dan menambah
     churn fee; stop 5% adalah pengaman terhadap pembalikan besar saja.
   - Selain itu: hold.
3. **Bila tidak memegang aset dan tidak ada order menunggu fill:**
   - Cooldown 4 step setelah jual pada aset yang sama.
   - Entry bila **dua syarat** terpenuhi:
     - `close > max(close 12 candle sebelumnya)` (breakout Donchian-12), dan
     - `(close / prev_high − 1) > 0,25 × volatilitas`, dengan volatilitas =
       std dev log return 1-step selama 12 candle terakhir.
   - Ukuran: 60% dari total holdings bila volatilitas < 0,4%/step, 40% bila
     lebih tinggi (vol-targeting sederhana). Ukuran dibatasi saldo BTC yang
     tersedia dikurangi order buy lain yang menunggu fill, sehingga order
     tidak pernah ditolak `insufficient_btc`.
   - Maksimum satu posisi per aset (tidak ada pyramiding).
4. **Fallback kelayakan hadiah:** bila belum ada satu pun filled trade sampai
   step 240, beli 20% pada aset dengan momentum 24-step terbaik. Tanpa ini,
   window yang datar akan menghasilkan 0 trade — dan entri tanpa filled trade
   tidak mendapat hadiah apa pun meski skornya 1,0. Biaya fallback ini kecil
   (diukur: −2,2% pada skenario bear buatan yang ekstrem; ~0% pada bootstrap).

## Yang sengaja TIDAK dilakukan

- **Tidak ada jadwal trade yang dihafal dari data practice.** Skor tertinggi
  leaderboard dev (1,4295 BTC, dicapai 28 entri) adalah optimum dynamic
  programming atas data yang sudah diketahui — tidak dapat ditransfer ke data
  final 11–14 Des yang belum ada saat entri dibuat. Bot ini memakai aturan
  kausal yang sama pada data apa pun.
- **Tidak ada prediksi regime biner.** Regime dipakai secara implisit: bot
  hanya masuk saat breakout terkonfirmasi; di pasar turun/bergerak datar ia
  diam di BTC. (Sesuai panduan ml4t-regime-awareness: regime untuk risk
  scaling, bukan timing in/out.)
- **Tidak ada leverage, tidak ada short.** Hanya long ETH/SOL/RAY vs BTC.
- **Tidak ada data masa depan.** Semua indikator memakai close yang sudah
  diterima; eksekusi terjadi di open candle berikutnya oleh harness.

## State internal (ledger mirror)

Bot meniru ledger harness dengan integer pBTC eksak: saldo BTC, kuantitas tiap
posisi (1e-12 unit), order menunggu fill, latest close tiap aset, harga entry
(harga fill open). Saat baris candle baru tiba, order yang jatuh tempo
diterapkan dulu (fill di open baris itu); bila aset tidak punya candle di step
berikutnya, order dibatalkan (meniru `no_candle`). Ekuitas = saldo BTC + Σ
posisi × latest close. Semua sizing dihitung dari ekuitas ini, sehingga
persentase `pct` yang dikirim selalu konsisten dengan definisi harness atas
"total holdings".

## Parameter final (dipilih dari evaluasi out-of-sample)

| Parameter | Nilai | Alasan |
|---|---|---|
| Warmup | 48 step | Indikator stabil; Donchian/vol butuh 12+ data |
| Donchian window | 12 candle (3 jam) | Terbaik di sweep bootstrap (vs 24/48) |
| Pengali volatilitas | 0,25 | Ambang breakout longgar; permukaan parameter datar (0,25–1,0 mirip) |
| Stop-loss | 5% dari entry | Lebih lebar lebih baik (1%→0,9856; 5%→1,0131 median bootstrap) |
| Cooldown setelah jual | 4 step | Mencegah whipsaw masuk-keluar |
| Sizing | 60% / 40% (vol rendah/tinggi) | Vol-targeting; maks 60% per entry |
| Fallback | step 240, 20% | Jaminan ≥1 filled trade |

## Hasil evaluasi (diukur dengan evaluator lokal yang meniru harness resmi)

Evaluator: `lab/evaluator.py` — reimplementasi eksak `ledger.ts` (integer
BigInt), tervalidasi terhadap baseline resmi `momentum-python` (skor identik
0,620892344722 BTC pada window practice).

| Uji | Skor (BTC) | Keterangan |
|---|---|---|
| Window practice penuh (1–4 Des, in-sample) | **1,0566** | Final 1,0786; DD 2,04%; 2 trade; fee 0,0062 |
| Bootstrap 40 window (median) | **1,0297** | p10 0,9619; worst 0,9354; menang vs hold 26/40 |
| Walk-forward 144 step (median) | 0,9795 | worst 0,9648 |
| Skenario bull (reli persisten) | 1,4947 | 2 trade |
| Skenario bear (tren turun) | 0,9776 | Hanya biaya fallback |
| Skenario sideways | 0,9726 | 2 trade |
| Skenario flash crash | 1,1438 | DD 2,12% |

Perbandingan kandidat lain (median bootstrap 40 window): Hold BTC 1,0000;
EMA Trend 0,9695; Momentum/RS 0,8519; Mean Reversion 0,9922; Cross-Asset
Rotation 0,9462; Regime Detection 0,9574; Adaptive Ensemble 0,9766; Ensemble
+ Drawdown Protection 0,9700. Breakout ini terpilih karena median tertinggi,
worst-case terbaik di antara finalis, jumlah trade terendah (fee minimal), dan
tidak ada rezim katastrofal.

**Catatan jujur:** keunggulan median atas hold hanya ~+3,0% dan bergantung
pada adanya tren multi-hari di window final. Bila window final datar,
perkiraan skor ~0,97–1,00. Target realistis: bertahan di semua rezim dan
menangkap reli bila terjadi — bukan mengejar skor ceiling dev (1,4295) yang
merupakan artefak overfitting data yang sudah diketahui.

## Kepatuhan teknis

- Python 3.13 standard library saja; `main.py` di root repo.
- Deterministik: tanpa waktu dinding, tanpa random, tanpa network. Dua run
  pada data yang sama menghasilkan jawaban identik byte-per-byte (terverifikasi
  pada window practice).
- Runtime: ~0,08 detik untuk 288 step (batas 300 detik).
- stderr kosong; exit bersih saat stdin ditutup; baris malformed dijawab hold.
- Lisensi: MIT (`LICENSE`).
- Verifikasi grader resmi (`grade-local --driver process`, 7 Des 2026):
  skor **1.056.588.967.116 pBTC** — identik dengan evaluator lokal sampai ke
  pBTC; 2 trade (ETH 1, SOL 1, RAY 0); **0 dari 864 keputusan rejected**;
  L1 regrade "reproduced byte for byte".
