# Reinforcement learning: go or no-go?

Owner: Kur. Drafted by Mahmoud's side; Kur to review and present. The team decides (decision 7).
**Recommendation: NO-GO.**

## What an agent would add

Today a fixed rule turns `prob_up` and the regime into BUY / SELL / HOLD. A
reinforcement learning (RL) agent would learn that rule by trial and error. In
theory it could learn two things thresholds cannot: to stay in a position to
save the spread, and to change its position size.

## Why not now

1. **There is no signal to act on.** An agent cannot create information. The
   frozen model scores AUC 0.50 on the test period, and none of the 84 threshold
   settings we tried on 2020-2022 earned a return clearly above zero
   (`reports/threshold_analysis.csv`). An agent given the same inputs would
   mostly learn noise.
2. **Too little data.** We have about 5,700 trading days per pair: one single
   history. RL normally needs far more experience than supervised learning, and
   replaying the same days many times means memorising them.
3. **No clean test left.** The test period (2023 on) was used once for the
   frozen model. An agent designed now could not get an honest final score.
4. **The literature is cautious.** The reviews in our plan report that studies
   often treat costs inconsistently and that costs eat into RL profits [9][10].
   A careful FX study with all costs reached a modest result [11].

## What it would take

Four pieces of work: an environment around our backtester, an agent, a search
over its settings, and repeated runs with different random seeds (RL results
vary a lot from seed to seed). The plan also asks for the time needed: Kur to
add his own estimate.

## How it would be tested fairly

| Part | Choice |
|---|---|
| Environment | `src/backtest/backtester.py`, unchanged |
| State on day D | only what is known at D's close: `prob_up`, regime, expected move, current position |
| Action | long, flat or short until the next close |
| Reward | next-day return minus the same spread costs |
| Training | walk-forward, up to 2019 at first, scored on 2020-2022 |
| Opponents | the threshold rule, always HOLD, buy and hold, random signals |
| Seeds | at least 10, all reported, not only the best |
| Final test | NEW data recorded after 2026-11-17, never 2023-2026 |

## When to change our mind

Revisit RL only if a model beats the base rate on new data by more than the
noise band. Without that, the honest best action is HOLD, and our rule already
does it.

References [9], [10] and [11] are in the source list of plan v2.
