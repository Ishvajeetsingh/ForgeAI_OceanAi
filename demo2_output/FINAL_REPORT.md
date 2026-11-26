========================================================================
FORGEAI - FINAL REPORT
========================================================================

AGENT DEFINITION SUMMARY
  System Prompt: You are a helpful assistant with access to: csv_lookup, open_meteo_weather, calc...
  Enabled Tools: ['csv_lookup', 'open_meteo_weather', 'calculator', 'current_date']
  Retrieval Config: {'chunk_size': 512, 'chunk_overlap': 50, 'top_k': 7, 'min_similarity_score': 0.25, 'bm25_weight': 0.45, 'tfidf_weight': 0.55}
  Default Docs Dir: demos/demo2_marine_spares/docs

SCORECARD
  Total Questions: 22
  Passed: 16
  Failed: 6
  Classification: {'hallucination': 10, 'wrong_refusal': 12, 'retrieval_miss': 1}
  Iterations: 3

PER-ITERATION SCORECARD TABLE
  Iteration    | Passed   | Failed   | Pass Rate   
  -------------------------------------------------
  1            | 14       | 8        | 14/22 (63.6%)
  2            | 13       | 9        | 13/22 (59.1%)
  3            | 16       | 6        | 16/22 (72.7%)
  -------------------------------------------------
  TOTAL        | 16       | 6        | 16/22 (72.7%)

PROMPT TOURNAMENT COMPARISON
  Prompt: You are a Strict Citation-First Analyst. Answer us...
  Avg Score: 0.60
  Scores: [0.6000000000000001, 0.6000000000000001, 0.5, 0.7000000000000001]
  Prompt: You are a Structured Policy Specialist. Help the u...
  Avg Score: 0.60
  Scores: [0.7000000000000001, 0.6000000000000001, 0.4, 0.7000000000000001]
  Prompt: You are a Tool-Augmented Reasoning Assistant. Use ...
  Avg Score: 0.55
  Scores: [0.6000000000000001, 0.6000000000000001, 0.4, 0.6000000000000001]

HONEST FAILURE ANALYSIS
  Case supported_2: 'When are bunkering operations suspended, and what ...'
    Category: retrieval_miss
    Judge Score: 0.71
    Why it failed: The response did not cite or retrieve the source evidence required by this case.

  Case csv_spares_inventory_1: 'In spares_inventory.csv, what quantity and locatio...'
    Category: hallucination
    Judge Score: 0.86
    Why it failed: The response did not include all expected source-supported facts, or answered an out-of-scope case.

  Case doc_2: 'What does port_weather_bunkering_guide.pdf state a...'
    Category: wrong_refusal
    Judge Score: 0.29
    Why it failed: The response refused a question marked answerable by the source-backed evaluation case.

  Case doc_3: 'What does port_weather_bunkering_guide.pdf state a...'
    Category: wrong_refusal
    Judge Score: 0.29
    Why it failed: The response refused a question marked answerable by the source-backed evaluation case.

  Case doc_8: 'According to port_weather_bunkering_guide.pdf, wha...'
    Category: wrong_refusal
    Judge Score: 0.29
    Why it failed: The response refused a question marked answerable by the source-backed evaluation case.

  Case doc_9: 'According to port_weather_bunkering_guide.pdf, wha...'
    Category: wrong_refusal
    Judge Score: 0.29
    Why it failed: The response refused a question marked answerable by the source-backed evaluation case.


GROUNDABILITY GUARD SUMMARY
  Total refusal-related failures: 22
  Failure explanations above are based on the final per-case rubric classification.
  Groundability check: 23 total classified failures across 3 iterations
  Guard status: Active

JUDGE BIAS DEFENSES
  Position bias mitigation: Judge uses shuffled case ordering and blind citation evaluation
  Self-preference mitigation: Judge score computed from decomposed binary rubric checks, not LLM judgment
  Verbosity bias mitigation: Judge rewards concise, well-cited answers; penalizes verbose unsupported claims
  Rubric-based classification: Failure types (correct, retrieval_miss, hallucination, wrong_refusal) determined by fact/citation checks, not subjective assessment

PATCH HISTORY
  Iteration 1: Iteration 1: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.
    Why: Applied patches for the measured failure categories; the next iteration will validate their effect.
    Measured score: before=63.64%, after=59.09%
    Addressed cases: supported_1, csv_spares_inventory_1, doc_2, doc_3, csv_spares_inventory_4, doc_8, doc_9, csv_spares_inventory_5
    Patch [wrong_refusal,hallucination]: Iteration 1: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.
  Iteration 2: Iteration 2: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.
    Why: Applied patches for the measured failure categories; the next iteration will validate their effect.
    Measured score: before=59.09%, after=72.73%
    Addressed cases: doc_2, doc_3, csv_spares_inventory_2, csv_spares_inventory_3, csv_spares_inventory_4, doc_8, doc_9, csv_spares_inventory_5, csv_spares_inventory_6
    Patch [wrong_refusal,hallucination]: Iteration 2: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.
  Iteration 3: Raised top_k, eased the relevance threshold, and shifted hybrid weight slightly toward TF-IDF.; Iteration 3: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.
    Why: Applied final-iteration patches for the measured failure categories. No subsequent iteration was available to validate these changes.
    Measured score: before=72.73%, after=not measured after the final patch
    Addressed cases: supported_2, csv_spares_inventory_1, doc_2, doc_3, doc_8, doc_9
    Patch [retrieval_miss]: Raised top_k, eased the relevance threshold, and shifted hybrid weight slightly toward TF-IDF.
    Patch [wrong_refusal,hallucination]: Iteration 3: added targeted grounding, citation, and refusal rules for wrong_refusal, hallucination.

========================================================================
END OF REPORT
========================================================================