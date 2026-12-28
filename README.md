# engine-distillation: Stockfish distilled into AlphaZero's network

**Chess**: [about 2,150 Elo](https://shehio.github.io/engine-distillation/experiments/#peak-elo)
against strength-limited Stockfish, distilled from Stockfish on ~46M
positions. The tightest measurement is 2,153 (R2 v2 ep 4, sims=8,000 vs
UCI=2,000, 95% CI [2,084, 2,235]). The best single reading is 2,301 (ep 14,
sims=4,000 vs UCI=1,800, CI [2,190, 2,601]); it is the highest of five evals
of that run at the same setting, which average 2,156. The network played
White in every game of these evals, so the absolute numbers probably lean
high; checkpoints compared with each other share the same bias.
**Go (9×9)**: [distilled from KataGo](https://shehio.github.io/engine-distillation/go/)
on 1.236M positions. An earlier claim of parity with KataGo @v=200 is
withdrawn: the student won 0 of 105 eval games as Black.
The headline chess run used **one L40S GPU: 18 GPU-hours to ep 14, 30 for all
25 epochs**. That is roughly three to four orders of magnitude less compute
than AlphaZero's training run, not counting the CPU time Stockfish spent
labeling positions.

Live narrative + method + ablations + self-play postmortems on the
site: **[shehio.github.io/engine-distillation](https://shehio.github.io/engine-distillation/)**.

## What's in here

| Pipeline | Code | Headline |
|---|---|---|
| Chess · soft distillation | [`experiments/distill-soft/`](./experiments/distill-soft/) | **About 2,150 Elo** (2,153, 95% CI [2,084, 2,235]); best single reading 2,301 [2,190, 2,601] |
| Chess · hard distillation | [`experiments/distill-hard/`](./experiments/distill-hard/) | ~1,185 Elo · soft-vs-hard ablation comparison point |
| Chess · self-play RL | [`experiments/selfplay/`](./experiments/selfplay/) | Faithful AlphaZero v1–v4 (+368 Elo vs random); from the distilled teacher, ungated **regresses ~370 Elo**, gated **doesn't climb** (its one promoted candidate measured ~170 Elo lower) ([postmortem](https://shehio.github.io/engine-distillation/next/#selfplay-postmortem)) |
| Go (9×9) · distillation | [`experiments/distill-go/`](./experiments/distill-go/) | 8×128 net on 1.236M KataGo-labeled positions · wins as White, 0 of 105 eval games as Black vs KataGo |
| Go (9×9) · self-play RL | [`experiments/distill-go/scripts/selfplay_loop.py`](./experiments/distill-go/scripts/selfplay_loop.py) | First completed multi-iter self-play in the project · iter 42 H2H vs prior = 21W/19L (Elo Δ +17 ± 100, no improvement) |
| Chess · MuZero (learned dynamics) | [`experiments/muzero-chess/`](./experiments/muzero-chess/) | Inconclusive: every measurement predates two later MCTS sign fixes ([#9](https://github.com/shehio/engine-distillation/pull/9)) ([postmortem](https://shehio.github.io/engine-distillation/next/#selfplay-gated-final)) |

All six share `wm_chess/` (board, network, MCTS, arena, catalog,
merge tools), the same on-disk `.npz` schema, and the same datagen +
training infrastructure (`infra-eks/`).

## Layout

```
.
├── wm_chess/                 Shared core: board, network, MCTS, arena, merge tools
├── experiments/
│   ├── selfplay/             Faithful AlphaZero (v1–v4 self-play, PUCT-MCTS, ResNet)
│   ├── distill-hard/         Hard-target distillation from Stockfish d6/d10
│   ├── distill-soft/         Soft multipv distillation — the headline pipeline
│   ├── muzero-chess/         MuZero on chess — learned dynamics, K-step unroll
│   ├── distill-go/           9×9 Go distilled from KataGo (+ selfplay_loop.py)
│   └── distill-go-spike/     The one-day go spike that motivated distill-go
├── infra-eks/                EKS manifests · Dockerfiles · daemons · bare-EC2 launchers
├── library/                  Indexed game library + auto-generated CATALOG.md
├── docs/notes/               Engineering notes — operational gotchas, infra patterns
├── site/                     Hugo site (the live narrative)
├── scripts/                  Cross-repo tooling (sync_experiments_log.py, ...)
├── EVALS.md                  Auto-eval daemon · UCI anchors · Elo math · bisection
├── EXPERIMENTS_LOG.md        Auto-generated from site/content/experiments.md
└── README.md                 you are here
```

The five chess packages (`wm_chess/` + 4 in `experiments/`) share one
`uv` workspace with a single `uv.lock` at root. The Go packages
(`experiments/distill-go`, `experiments/distill-go-spike`) are
standalone — they each have their own `uv.lock` and `uv sync` from
their own directory.

## Quick start

```bash
# Chess workspace
uv sync --all-packages --extra test
uv run --project wm_chess               python -m pytest wm_chess/tests/
uv run --project experiments/selfplay   python -m pytest experiments/selfplay/tests/

# Go (standalone)
cd experiments/distill-go && uv sync --extra test && uv run python -m pytest tests/

# AWS pipeline work
cp .env.example .env       # fill in account / bucket names
```

End-to-end pipelines (datagen → training → eval) live under
`infra-eks/`. The launchers in `infra-eks/launchers/` reproduce any
single experiment on a bare EC2 box; the EKS Indexed Jobs in
`infra-eks/k8s/` are the parallel-datagen path.

## Headline results

| | Number | Source |
|---|---|---|
| Chess · tightest-CI measurement | **2,153 Elo** (CI [2,084, 2,235]) | R2 v2 ep 4, sims=8,000, vs UCI=2,000, White in every game |
| Chess · best single reading | 2,301 Elo (CI [2,190, 2,601]) | R2 v2 ep 14, sims=4,000, vs UCI=1,800, White in every game; highest of five evals averaging 2,156 |
| Chess · self-play improvement so far | none — ungated (attempt #7) regressed to ~1,730; gated (full 24h run) promoted one candidate, which then measured 1,931 against the teacher's ~2,101 | [postmortem](https://shehio.github.io/engine-distillation/next/#selfplay-postmortem) |
| Go · 9×9 distillation vs KataGo @v200 | 15 of 30 at ep 15, all as White (0 of 15 as Black), so not parity ([details](https://shehio.github.io/engine-distillation/go/)) | 30 games, komi 7.5 |
| Go · self-play improvement | +17 ± 100 Elo over prior at iter 42 (about 9h into a 24h run, one L4 GPU) | h2h, 40 games, alternating colors |

## Tests + CI

GitHub Actions runs every workspace member's test suite on every push
to main (`.github/workflows/ci.yml`). A separate job regenerates
`EXPERIMENTS_LOG.md` from the site and fails if it diverges, so the
two stay in sync by construction.

| Package | Tests |
|---|---:|
| `wm_chess` (shared core) | 84 |
| `experiments/selfplay` | 57 |
| `experiments/distill-hard` | 6 |
| `experiments/distill-soft` | 104 |
| `experiments/muzero-chess` | 51 |
| `experiments/distill-go` | 56 |
| `scripts/` (sync tooling) | 16 |
| **Total** | **~374** |

## References

- Silver et al., [*Mastering Chess and Shogi by Self-Play (AlphaZero)*](https://arxiv.org/abs/1712.01815) (2017)
- Schrittwieser et al., [*Mastering Atari, Go, Chess and Shogi by Planning with a Learned Model (MuZero)*](https://arxiv.org/abs/1911.08265) (2019)
- Wu, [*Accelerating Self-Play Learning in Go (KataGo)*](https://arxiv.org/abs/1902.10565) (2019)
- [Leela Chess Zero](https://lczero.org) — self-play AlphaZero engine; the prior-plus-self-play idea this project adapts (we build the prior by distilling Stockfish, not by self-play)

Comparison pages on the site: [vs AlphaZero](https://shehio.github.io/engine-distillation/vs-alphazero/) · [vs Lc0](https://shehio.github.io/engine-distillation/vs-leela/) · [vs MuZero](https://shehio.github.io/engine-distillation/vs-muzero/)
