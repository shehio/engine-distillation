---
title: "Go: 9x9 Distillation from KataGo"
subtitle: "8x128 ResNet, 1.236M positions, and a result that depends on color"
next: "/experiments/"
aliases:
  - /go-9x9/
  - /distill-go/
---

## Headline

A 9×9 Go agent distilled from KataGo (multipv=8 at v=400, ~1.236M
positions) scores 15 of 30 against KataGo at 200 visits after 15 epochs.
This page used to call that parity. **That claim is withdrawn**: all 15
wins came as White, and the student lost all 15 games as Black. A 50% score
made of 100% and 0% measures which color won, not equal strength, so the
Elo gaps below should not be read as strength, and the student gets no
absolute Elo. The cause of the Black-side losses is not known yet.

| ckpt | sims | opponent | win rate | Elo gap |
|---|---:|---|---|---:|
| ep 5 | 100 | KataGo @ v200 | 4/30 = 13% | **−325** [−500, −150] |
| ep 11 | 100 | KataGo @ v200 | 14/30 = 47% | **−23** [−145, +99] |
| **ep 15** | **100** | **KataGo @ v200** | **15/30 = 50%** | **0** [−122, +122] |
| ep 19 | 100 | KataGo @ v50 | 10/30 = 33% | −120 [−249, +8] *(weaker anchor, wider CI)* |
| ep 19 | 800 | KataGo @ v200 | 15/30 = 50% | 0 [−122, +122] |

The per-game logs split by color, and the student lost every game it played as
Black, 0 of 105 across all seven evals:

| ckpt | sims | opponent | as White | as Black |
|---|---:|---|---:|---:|
| ep 5 | 100 | KataGo @ v200 | 4/15 | 0/15 |
| ep 11 | 100 | KataGo @ v200 | 14/15 | 0/15 |
| ep 15 | 100 | KataGo @ v200 | 15/15 | 0/15 |
| ep 15 | 100 | KataGo @ v400 | 13/15 | 0/15 |
| ep 15 | 100 | KataGo @ v800 | 14/15 | 0/15 |
| ep 19 | 800 | KataGo @ v200 | 15/15 | 0/15 |
| ep 19 | 100 | KataGo @ v50 | 10/15 | 0/15 |

From ep 5 to ep 15 the wins as White rose from 4 to 15 of 15, then stopped
changing. The wins as Black never moved from zero.

The earlier spike (4×64 net, 5K positions, KataGo @ v100 teacher)
scored **Elo −147** vs KataGo @ v30. That opponent differs from the ones
above, and the color split distorts the newer scores, so no Elo gain over
the spike is claimed.

## Anchoring KataGo @v=200 to an Absolute Elo {#absolute-elo}

This calibration is about the opponent, KataGo @v=200, not the student: it
places that opponent on an absolute Go-Elo scale. Run 2026-05-26 18:21 UTC (`i-07a0f9582d96fcd9a`,
g6.xlarge OD): **100 games KataGo @v=200 vs GnuGo L10 on 9×9, komi 7.5,
anchor GnuGo = 1,800 Elo** (assumed; a conventional single-digit-kyu
Go-Elo estimate, *not* the AlphaGo-paper scale, see caveat below).

```
KataGo @v=200  vs  GnuGo L10  (100 games, 9×9):  100 W / 0 D / 0 L
Score 1.000, 95% CI [0.963, 1.000]
Elo gap (KataGo − GnuGo) ≥ +566  (lower 95% bound; upper bound
                                   uninformative: score saturation)
→ KataGo @v=200 absolute Elo  ≥  2,366  (lower 95% CI)
→ Point estimate  ≈  5,400: clamped, ignore
```

The lower bound is real (gnugo competently lost 100 games in 640 sec
total wallclock), the point estimate is not (a 100-0 sweep blows up
the Elo conversion at the upper end).

This bound does **not** carry over to the student, because the student is
not at parity with KataGo @v=200 (see above). The "true" KataGo @v=200 Elo is
probably substantially higher (community estimates put modern KataGo
small-board networks at 2,800+ on 9×9) but pinning it requires a
stronger anchor than GnuGo. Pachi 1.0 from Ubuntu apt was the obvious
candidate but deadlocks in non-TTY containers regardless of playout
count; CrazyStone / Aya / Lc0 would each need new docker integration.

**Anchor caveat.** The ≈1,800 GnuGo figure is an *assumption* on a
conventional Go-Elo scale; it is **not** from the AlphaGo paper. That
paper (Silver et al., Nature 2016, Extended Data Table 6) actually rates
GnuGo 3.8 (level 10) at **431 Elo** on its own compressed BayesElo scale
(anchored to Fan Hui = 2,908; the ~1,800–1,900 entries there are Zen and
CrazyStone, not GnuGo). So **≥ 2,366 is only valid on a scale where GnuGo
L10 ≈ 1,800**; treat the absolute number as anchor-dependent. The lower
*bound* (KataGo @v=200 beats GnuGo by ≥ 566 Elo) is robust regardless of
the anchor.

→ launcher: [`infra-eks/launchers/calibrate-katago-vs-gnugo.sh`](https://github.com/shehio/engine-distillation/blob/main/infra-eks/launchers/calibrate-katago-vs-gnugo.sh) ·
result: `s3://wm-chess-library-594561963943/go-calibration/katago-v200-vs-gnugo-l10-20260526T1821Z.txt`

## What's the Setup

| | value |
|---|---|
| board | 9×9 |
| teacher | KataGo @ 400 visits, multipv=8, T=1 |
| games generated | 32K self-play games (~1.236M positions) |
| network | 8 blocks × 128 channels (~9.6M params) |
| input planes | 4 (current board + side-to-move + ones) |
| training | 20 epochs, Adam, LR=1e-3, MPS local |
| eval opponent | KataGo at fixed visits (v50, v200, v800) |
| eval scale | 30 games per measurement, alternating colors |

## Training Trajectory (sims=100, v200 anchor)

```
ep 5  ─────────  −325 (White 4/15,  Black 0/15)
ep 11 ───        −23  (White 14/15, Black 0/15)
ep 15 ──         0    (White 15/15, Black 0/15)
ep 19 ──         0    (White 15/15, Black 0/15, sims=800)
```

The big gain is between ep 5 and ep 11 (+302 Elo in 6 epochs).
Between ep 11 and ep 15 we gain another +23. After ep 15, no
further improvement. With every White game won and every Black game lost,
this score cannot rise until the Black side is fixed.

## Sims Sweep: Does More Search Help?

| ckpt | sims | opponent | Elo gap |
|---|---:|---|---:|
| ep 15 | 100 | KataGo @ v200 | 0 |
| ep 19 | 800 | KataGo @ v200 | 0 |

**Unanswered.** This section used to report +23 Elo at ep 19 from sims=100 to
sims=800, but no ep 19 eval at sims=100 against v200 exists; the −23 was ep
11's score. The two rows above are also both stuck at the color split (15 of
15 as White, 0 of 15 as Black), so they have no room to show a gain.

If we want significantly more Elo from this agent, the lever isn't
"more sims at eval"; it's "more capacity / more data / self-play."

## What Failed Mode Did *Not* Trigger

The 250K-positions MPS chess distillation famously **regressed**
to the small-network baseline because of soft-target dilution
([results.md §3](https://github.com/shehio/engine-distillation/blob/main/experiments/distill-soft/results.md)).
Go *did not* regress: wins as White rose from 4 to 15 of 15. The difference:

- Go uses 8 multipv at the KataGo teacher's softmax, but Go's
  policy distribution is naturally less peaked than chess (more
  candidate moves are nearly equivalent in many positions). So
  the "soft targets dilute signal" failure mode is less acute.
- Go training had **30× more positions than the 250K MPS chess
  run** (1.236M vs 250K), proportional to the network size jump
  (8×128 vs 20×256), so positions-per-parameter was healthier.

## Comparing to Chess

Chess and Go distillation hit very different ceilings against
their respective teachers:

| | chess | Go |
|---|---|---|
| teacher | Stockfish d10/d15 (~2,200-2,500 Elo) | KataGo @ v400 |
| best student vs teacher (matched sims) | tied with d10 in H2H | 15/30 vs KataGo@v200, all as White |
| sims=N → sims=4×N Elo bump | +200 | not measured |
| jumps from initial to peak | +900 (1,180 → 2,189) | White wins 4/15 → 15/15 (ep 5 → ep 15); Black 0/15 throughout |

For chess, **distillation saturates near the teacher's strength at the
search depth the student was trained at.** Go cannot support that claim
until the Black side is fixed. Going beyond requires self-play (the [next-step](/next/)).

## Code

- [`experiments/distill-go/`](https://github.com/shehio/engine-distillation/tree/main/experiments/distill-go): datagen, training, eval
- [`infra-eks/launchers/eval-go-9x9-8x128.sh`](https://github.com/shehio/engine-distillation/blob/main/infra-eks/launchers/eval-go-9x9-8x128.sh): EC2 eval launcher (used for all the v200 numbers above)
- Checkpoints in S3:
  `s3://wm-chess-library-594561963943/go-9x9-mpv8-gpu-v400-20260521T1230Z/checkpoints/9x9-8x128-20260522T0625Z/`

## What's Next for Go

In rough order of expected information per dollar:

1. **Higher KataGo visits** (v400, v800): does the plateau hold
   when the opponent gets stronger? Will tell us where the agent
   sits on the absolute scale. ~$1, ~40 min. **Done:** 13 of 30 at v400
   and 14 of 30 at v800, every win as White.
2. **Self-play RL on top of ep 15**: Go is where AlphaZero-style
   self-play *really* shines (KataGo's whole training was self-play,
   no teacher). Bootstrap from the ep 15 ckpt
   and let it diverge into something better. ~$50-100.
3. More data (5M+ positions) + retrain at same architecture.
4. Bigger network (12×128 or 8×256) at the current data.
5. Scale to 13×13 or 19×19 board: different experiment entirely.
