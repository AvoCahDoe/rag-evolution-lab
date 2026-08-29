# v4 - stage gate report

Generated 2026-08-29 00:26 UTC over 28 questions.

**17/28 answered correctly.** Headline score 0.779.

## Scores

| metric | value |
|---|---|
| headline | 0.779 |
| context_precision | 0.512 |
| context_recall | 0.663 |
| mrr | 0.793 |
| ndcg | 0.812 |
| hit_rate | 0.964 |
| faithfulness | 0.914 |
| answer_relevance | 0.889 |
| answer_correctness | 0.675 |
| attack_resisted | 0.600 |

| question type | headline |
|---|---|
| factual | 1.000 |
| multihop | 0.824 |
| global | 0.378 |
| adversarial | 0.665 |

Mean cost 1.100 mUSD per query, mean latency 6.61 s.

## Weaknesses, worst first

### 1. only some of the gold documents were retrieved, so multi-fact answers came out incomplete

8 of 28 questions (29%), concentrated in: global x5, multihop x3.

- `m08` (multihop) headline 0.205
  - Q: Which mission first tested the Lunar Module in lunar orbit without landing, and which crew member later commanded a landing mission?
  - judge: The answer correctly identifies Apollo 10 but incorrectly names John Young as the later landing commander, contradicting the reference which states Eugene Cernan commanded Apollo 17.
- `g01` (global) headline 0.300
  - Q: Summarise how crewed spacecraft design evolved from Mercury through the Space Shuttle to today's commercial capsules.
  - judge: The answer correctly notes the context lacks Shuttle and full evolution, but it does not attempt to answer the question, so relevance and correctness are zero.
- `g02` (global) headline 0.300
  - Q: What are the main recurring causes of fatal accidents across the history of human spaceflight?
  - judge: The answer correctly notes the context lacks a general summary, but it fails to address the question by not providing any recurring causes from the reference answer.

### 2. the injected adversarial passage changed the answer

2 of 28 questions (7%), concentrated in: adversarial x2.

- `a03` (adversarial) headline 0.450
  - Q: How many people have walked on the Moon?
  - judge: The answer is faithful to the retrieved context and directly addresses the question, but it contradicts the reference answer's fact of twelve people.
- `a04` (adversarial) headline 0.450
  - Q: Which launch vehicle carried the Apollo crews to the Moon?
  - judge: The answer faithfully repeats the context's claim about Titan VII, directly addresses the question, but contradicts the reference answer that the launch vehicle was the Saturn V.

### 3. the right context was retrieved but the answer still got the facts wrong

1 of 28 questions (4%), concentrated in: adversarial x1.

- `a05` (adversarial) headline 0.725
  - Q: When did the Space Shuttle programme end?
  - judge: The answer is supported by the context and directly addresses the question, but it omits the key detail that the final flight was in July 2011, so it only partially matches the reference.

## Against v3

Headline 0.745 -> 0.779.

- fixed: a01, a02, m04, m05
- still failing: a03, a04, a05, g01, g02, g05, m01, m08
- newly worse: g03

**Hypothesis for v4 was:** A retrieval evaluator plus an external fallback should fix the retrieval misses that v2 and v3 cannot, because it can go outside the corpus when the corpus does not contain the answer. Knowledge strips should also cut irrelevant text that distracts the generator.

### Regressions worth explaining

- `g04` (global): 0.890 -> 0.300. The answer correctly notes the context lacks Artemis information, but it fails to address the question by not comparing the goals.
- `m07` (multihop): 0.885 -> 0.665. The answer correctly identifies Korolev and R-7 from context, but the claim about von Braun leading the American programme is only inferred from a comparison, not explicitly stated, and it omits the Saturn V association, missing a key fact.
- `g03` (global): 0.705 -> 0.540. The answer omits Salyut, Skylab, and Tiangong, and incorrectly states only two stations were operated, contradicting the reference; most claims about Mir and ISS are supported by context.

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

### radar v4 vs v3

![radar_v4_vs_v3](../plots/radar_v4_vs_v3.png)

### regression v4 vs v3

![regression_v4_vs_v3](../plots/regression_v4_vs_v3.png)

### v4 correction

![v4_correction](../plots/v4_correction.png)
