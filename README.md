# LLM Prompt Evaluation Lab

Would you show a vacancy under **No experience required** if the employer never specified a minimum?

This Python experiment compares four ways to extract the employer, role and minimum years from a vacancy. It checks the answer twice. Python compares fields with a reference. A second language model judges whether differences change the meaning.

## Try it in 30 seconds

From this folder, with Python 3.10 or newer, run:

~~~sh
python lab.py
python -m unittest -v
~~~

No key or dependencies are needed for the demo. It tries a fixed prediction of zero years against two nearly identical ads. The first explicitly accepts beginners (3/3). The second leaves the threshold open (2/3). Both predictions are valid JSON.

## What motivated the experiment

In a separate pilot with ten postings, all 40 outputs were parseable after processing. The judge accepted a trailing period in a company name that exact matching penalised. It also gave partial credit for a missing value where the ad explicitly said zero. I would keep a deterministic check on eligibility and use the judge to review wording.

| Pilot strategy | Matched fields | Average judge score /25 |
|---|---:|---:|
| Zero-shot | 28/30 | 24.6 |
| Few-shot | 28/30 | 25.0 |
| Structured | 28/30 | 24.2 |
| Chain-of-thought | 29/30 | 25.0 |

This repository uses ten newly written examples in [postings.json](postings.json). The pilot used different data and prompts. These numbers describe that pilot only. One field separated the leaders.

## Run a new comparison

In a virtual environment, install the packages and set OPENAI_API_KEY in your environment or a private local .env file. Check access to both models and update the illustrative token rates in lab.py before estimating spend.

~~~sh
python -m pip install -r requirements.txt
python lab.py --live
~~~

Each live run sends 40 extraction requests to gpt-4o-mini and 40 evaluations to gpt-4o at temperature zero. Charges apply. Only use public or fictional postings. The judge sees the posting, reference and prediction. The extractor sees no reference answers.

The run replaces extractions.json, results.json and comparison.md in the working directory. The table reports matching fields per posting (0–3), recoverable JSON rate, judge score, extraction cost and median extraction latency. Judge cost is printed separately. The judge starts at one point and awards 0, 4 or 8 per field. Check its explanations against the original text before relying on partial credit.
