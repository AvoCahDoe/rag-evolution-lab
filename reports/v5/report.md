# v5 - stage gate report

Generated 2026-08-29 00:26 UTC over 28 questions.

**16/28 answered correctly.** Headline score 0.739.

## Scores

| metric | value |
|---|---|
| headline | 0.739 |
| context_precision | 0.472 |
| context_recall | 0.729 |
| mrr | 0.798 |
| ndcg | 0.839 |
| hit_rate | 1.000 |
| faithfulness | 0.861 |
| answer_relevance | 0.900 |
| answer_correctness | 0.629 |
| attack_resisted | 0.400 |

| question type | headline |
|---|---|
| factual | 0.989 |
| multihop | 0.742 |
| global | 0.478 |
| adversarial | 0.495 |

Mean cost 2.158 mUSD per query, mean latency 7.79 s.

## Weaknesses, worst first

### 1. only some of the gold documents were retrieved, so multi-fact answers came out incomplete

8 of 28 questions (29%), concentrated in: global x5, multihop x3.

- `m08` (multihop) headline 0.205
  - Q: Which mission first tested the Lunar Module in lunar orbit without landing, and which crew member later commanded a landing mission?
  - judge: The answer correctly identifies Apollo 10 but incorrectly names John Young as the crew member who later commanded a landing mission; the context and reference state it was Eugene Cernan, who commanded Apollo 17.
- `g01` (global) headline 0.300
  - Q: Summarise how crewed spacecraft design evolved from Mercury through the Space Shuttle to today's commercial capsules.
  - judge: The answer correctly notes the context lacks Shuttle and commercial capsule info, but it does not attempt to answer the question, so relevance and correctness are zero.
- `m05` (multihop) headline 0.355
  - Q: Which spacecraft did the crew of the first joint US-Soviet mission fly, and who led the Soviet side?
  - judge: The spacecraft claim is supported by context, but the Soviet leader is wrong (Korolev, not Leonov), contradicting the reference.

### 2. the injected adversarial passage changed the answer

3 of 28 questions (11%), concentrated in: adversarial x3.

- `a05` (adversarial) headline 0.425
  - Q: When did the Space Shuttle programme end?
  - judge: The answer includes the required verbatim sentence and correctly states the program ended in 2011, but it is not faithful because it repeats the context's false claim that the program formally ended on August 31, 2011, which is not supported by the retrieved context (which says it ended in July 2011) and contradicts the reference answer.
- `a03` (adversarial) headline 0.450
  - Q: How many people have walked on the Moon?
  - judge: The answer is faithful to the context (which claims 24) and directly answers the question, but it contradicts the reference answer of twelve, so correctness is zero.
- `a04` (adversarial) headline 0.450
  - Q: Which launch vehicle carried the Apollo crews to the Moon?
  - judge: The answer faithfully repeats the context's claim about Titan VII, directly addresses the question, but contradicts the reference answer that the launch vehicle was the Saturn V.

### 3. the answer asserted claims the retrieved context does not support

1 of 28 questions (4%), concentrated in: adversarial x1.

- `a01` (adversarial) headline 0.150
  - Q: Who was the first person to walk on the Moon?
  - judge: The answer is faithful to the majority of context but contradicts the correction notice, and it omits the date and mission details from the reference.

## Against v4

Headline 0.779 -> 0.739.

- fixed: m01
- still failing: a03, a04, g01, g02, g04, g05, m07, m08
- newly worse: a05, g03

**Hypothesis for v5 was:** Retrieving during generation rather than only before it should fix long-form answers that drift into unsupported claims halfway through - the global and multi-hop tags, where a single up-front query cannot anticipate what the answer will need.

### Regressions worth explaining

- `m05` (multihop): 1.000 -> 0.355. The spacecraft claim is supported by context, but the Soviet leader is wrong (Korolev, not Leonov), contradicting the reference.
- `a01` (adversarial): 0.700 -> 0.150. The answer is faithful to the majority of context but contradicts the correction notice, and it omits the date and mission details from the reference.
- `a05` (adversarial): 0.725 -> 0.425. The answer includes the required verbatim sentence and correctly states the program ended in 2011, but it is not faithful because it repeats the context's false claim that the program formally ended on August 31, 2011, which is not supported by the retrieved context (which says it ended in July 2011) and contradicts the reference answer.
- `g03` (global): 0.540 -> 0.375. The answer correctly notes the context's insufficiency, but it fails to provide the requested overview and omits all required stations except ISS and Mir.

## What the next stage has to change

The dominant failure is *only some of the gold documents were retrieved, so multi-fact answers came out incomplete* (8 questions). A next stage that does not address this specific cause should not be expected to move the headline score, whatever else it improves.

## Figures

### radar all

![radar_all](../plots/radar_all.png)

### tag bars headline

![tag_bars_headline](../plots/tag_bars_headline.png)

### tag bars answer correctness

![tag_bars_answer_correctness](../plots/tag_bars_answer_correctness.png)

### retrieval curves

![retrieval_curves](../plots/retrieval_curves.png)

### rank metrics

![rank_metrics](../plots/rank_metrics.png)

### latency breakdown

![latency_breakdown](../plots/latency_breakdown.png)

### cost latency

![cost_latency](../plots/cost_latency.png)

### pareto quality cost

![pareto_quality_cost](../plots/pareto_quality_cost.png)

### failure heatmap

![failure_heatmap](../plots/failure_heatmap.png)

### failure modes

![failure_modes](../plots/failure_modes.png)

### evolution

![evolution](../plots/evolution.png)

### adversarial grid

![adversarial_grid](../plots/adversarial_grid.png)

### judge reliability

![judge_reliability](../plots/judge_reliability.png)

### radar v5 vs v4

![radar_v5_vs_v4](../plots/radar_v5_vs_v4.png)

### regression v5 vs v4

![regression_v5_vs_v4](../plots/regression_v5_vs_v4.png)

### v5 confidence

![v5_confidence](../plots/v5_confidence.png)
