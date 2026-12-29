# LLM Prompt Evaluation Lab

**Four identical answers. Two different grades.** A job ad asked for three to six years of experience. All four prompts extracted the correct minimum of three. The AI judge awarded full credit once and partial credit three times.

This experiment compares four ways to extract the employer, job title and minimum years of experience from ten fictional vacancies. It pairs a deterministic field check with an independent language model review.

## Results from the measured run

Each strategy processed the same ten postings with GPT-4o-mini at temperature zero. GPT-4o reviewed the 40 predictions at temperature zero. All 40 responses parsed successfully after processing.

| Strategy | Correct fields | Accuracy | Judge mean /25 | Median latency | Extraction cost |
|---|---:|---:|---:|---:|---:|
| Few-shot | 30/30 | 100% | 25.0 | 2.574 s | $0.0005529 |
| Zero-shot | 29/30 | 96.67% | 24.2 | 2.689 s | $0.0002478 |
| Chain-of-thought | 29/30 | 96.67% | 23.8 | 2.711 s | $0.0004665 |
| Structured | 28/30 | 93.33% | 23.4 | 2.379 s | $0.0003846 |

Few-shot matched every reference field. Zero-shot missed one field at less than half the cost. Structured had the lowest median latency. A single field changes accuracy by 3.33 percentage points on this sample. I would repeat the comparison on unseen postings before picking a production prompt.

[View the generated comparison table](comparison.md) for mean accuracy per posting on a 0–3 scale and parse rates.

## Why the judge needs a check

Posting P04 reads “Mint Pier is hiring: QA Lead. Three to six years in automation.” The requested field is the **minimum**. All four parsed responses matched this reference exactly.

~~~json
{"company":"Mint Pier","role":"QA Lead","years_experience_required":3}
~~~

| P04 | Zero-shot | Few-shot | Structured | Chain-of-thought |
|---|---:|---:|---:|---:|
| Field matches | 3/3 | 3/3 | 3/3 | 3/3 |
| Judge score | 21/25 | 25/25 | 21/25 | 21/25 |

The judge deducted points three times for omitting the upper bound. The upper bound was outside the task. The judge received the same posting, parsed values and reference, without the strategy name. This run shows inconsistency but cannot establish its cause. A useful follow-up would explicitly define range handling in the rubric and repeat identical evaluations.

A second check concerns eligibility. P01 explicitly welcomes people with zero years of experience. P02 gives no fixed threshold. A filter for entry-level openings should preserve the distinction between zero and unknown. I would enforce that rule in code and use model review for ambiguous wording.

## Evaluation cost

| Stage | Calls | Estimated USD |
|---|---:|---:|
| Extraction | 40 | $0.0016518 |
| Judge | 40 | $0.0416850 |
| **Total** | **80** | **$0.0433368** |

Judging cost about **25.2 times** as much as extraction. Estimates use measured token usage and the rates in [lab.py](lab.py). Input and output rates per million tokens were $0.15 and $0.60 for extraction, and $2.50 and $10.00 for judging. Check the rates before budgeting for another run.

## Try it offline

From the repository root, use Python 3.10 or newer. The demo and tests use the standard library and require no credentials.

~~~sh
python lab.py
python -m unittest -v
~~~

The demo tries the same fixed prediction of zero years on P01 and P02. It scores 3/3 and 2/3 respectively.

## Run a new experiment

1. Install dependencies in a virtual environment with `python -m pip install -r requirements.txt`.
2. Set `OPENAI_API_KEY` in your environment or a private local `.env` file. The account needs access to both models.
3. Run `python lab.py --live`. This sends the postings for extraction and the predictions and references for evaluation. API charges apply.

The run writes `extractions.json`, `results.json` and `comparison.latest.md` in the working directory. These local outputs are ignored by Git and replaced on subsequent runs. The tracked [comparison.md](comparison.md) preserves the reported experiment. Timing and model responses can vary.

## Data and scoring

- [Job snippets](data/job_snippets.jsonl) contain only IDs and posting text. Each extraction prompt receives the text.
- [Golden set](data/golden_set.jsonl) contains reference answers joined by ID during evaluation. Both files must contain the same unique IDs.
- The parser accepts JSON objects, including objects surrounded by Markdown or prose. Field matching ignores case and surrounding whitespace and accepts a trailing plus on years. A missing field loses credit even when the expected value is null.
- The judge starts at 1 point and awards 0, 4 or 8 per field. Its explanations are saved in `results.json` for review.
