"""Compare four extraction prompts. Default mode is a free, offline walkthrough."""
import argparse
import asyncio
import json
import time
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def load_jsonl(filename):
    lines = (DATA / filename).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError(f"{filename} must contain records with unique IDs")
    return rows


snippets = load_jsonl("job_snippets.jsonl")
golden = load_jsonl("golden_set.jsonl")
if {x["id"] for x in snippets} != {x["id"] for x in golden}:
    raise ValueError("Posting and reference IDs must match")

MODEL = 'gpt-4o-mini'
JUDGE_MODEL = 'gpt-4o'
TEMPERATURE = 0.0

# Cost rates ($ per token) — illustrative estimates
RATES = {
    'gpt-4o-mini': {'in': 0.15 / 1_000_000, 'out': 0.60 / 1_000_000},
    'gpt-4o':      {'in': 2.50 / 1_000_000, 'out': 10.00 / 1_000_000},
}

ASK = "Extract company, role and years_experience_required (minimum integer or null if absent) as a JSON object."
def prompt_zero_shot(snippet_text: str) -> list[dict]:
    """Strategy 1 — zero-shot. Just ask, no examples, no persona."""
    return [
            {"role": "system", "content": ASK},
            {"role":"user", "content": snippet_text}
        ]
def prompt_few_shot(snippet_text: str) -> list[dict]:
    """Strategy 2 — few-shot. Include 2-3 worked examples in the prompt."""
    instruction = f"""{ASK} Here are some examples:
    <Example 1>
        <input> Finch Bay is hiring a Senior Engineer with 5+ years of backend development experience.</input>
        <output> {{"company": "Finch Bay", "role": "Senior Engineer", "years_experience_required": 5}} </output>
    </Example 1>
    <Example 2>
        <input> Quill needs a QA Lead, years unspecified. </input>
        <output> {{"company": "Quill", "role": "QA Lead", "years_experience_required": null}} </output>
    </Example 2>
    <Example 3>
        <input> Nova welcomes new graduates as Test Engineer, no experience needed. </input>
        <output> {{"company": "Nova", "role": "Test Engineer", "years_experience_required": 0}} </output>
    </Example 3>

    Return the JSON object with the following fields:
    - company: string
    - role: string
    - years_experience_required: integer or null
    """
    return [
            {"role": "system", "content": instruction},
            {"role":"user", "content": snippet_text}
        ]

schema = {
    "type": "object",
    "properties": {
        "company": {
            "type": "string"
        },
        "role": {
            "type": "string"
        },
        "years_experience_required": {
            "type": ["integer", "null"]
        }
    },
    "required": [
        "company",
        "role",
        "years_experience_required"
    ],
    "additionalProperties": False
}
def prompt_structured(snippet_text: str) -> list[dict]:
    """Strategy 3 — structured / role-based. Use a system prompt with a persona and explicit JSON schema."""
    instruction = f"""You are an expert technical recruiter specialising in extracting structured information from job postings.
    Return only a valid JSON object conforming to this schema: {json.dumps(schema)}

    Rules:
    - Extract the minimum years of experience.
    - If experience is unspecified ex: entry level or fresher, return null.
    - Do not invent information.
    - If no prior experience is explicitly required, return 0
    - Do not include explanations or markdown.
    """
    return [
            {"role": "system", "content": instruction},
            {"role":"user", "content": snippet_text}
        ]


def prompt_cot(snippet_text: str) -> list[dict]:
    """Strategy 4 — chain-of-thought. Ask the model to reason before answering."""
    instruction = """
            As an expert recruiter you need to extract the company, role and minimum years of experience from the given job posting.

            Think step by step before answering.

            1. Identify the company hiring for the position.
            2. Identify the complete job title.
            3. Identify any experience requirements.
            4. Convert written numbers into integers.
            5. If a range is specified, select the minimum value.
            6. If no experience requirement is stated, use null.
            7. If no prior experience is explicitly required, return 0
            8. Verify the extracted values against the original text.

            Return only the final JSON object containing:
            - company
            - role
            - years_experience_required

            Do not include reasoning, explanations or markdown.
    """
    return [{"role":"system", "content":instruction}, {"role":"user", "content":snippet_text}]


STRATEGIES = {
    'zero_shot': prompt_zero_shot,
    'few_shot': prompt_few_shot,
    'structured': prompt_structured,
    'cot': prompt_cot,
}

def parse(text):
    """Accept a single object surrounded by fences or explanatory prose."""
    try:
        obj = json.loads(text)
    except ValueError:
        try:
            obj = json.loads(text[text.index("{"):text.rindex("}") + 1])
        except ValueError:
            return None
    return obj if isinstance(obj, dict) else None

async def run_one(strategy_name: str, snippet: dict) -> dict:
        prompt_function = STRATEGIES[strategy_name]
        messages = prompt_function(snippet["snippet"])
        start_time = time.perf_counter()

        response = await client.chat.completions.create(
            model=MODEL,
            temperature=TEMPERATURE,
            messages=messages
        )
        latency = time.perf_counter() - start_time
        raw_response = response.choices[0].message.content or ""
        parsed_response = parse(raw_response)
        input_tokens = response.usage.prompt_tokens
        output_tokens = response.usage.completion_tokens

        cost = (input_tokens * RATES[MODEL]["in"] + output_tokens * RATES[MODEL]["out"])
        return {
                    "strategy": strategy_name,
                    "snippet_id": snippet["id"],
                    "raw_response": raw_response,
                    "parsed": parsed_response,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": cost,
                    "latency_s": latency
                }

async def run_all() -> list[dict]:
    tasks = []
    for strategy_name in STRATEGIES:
        for snippet in snippets:
            task = run_one(strategy_name, snippet)
            tasks.append(task)
    print(f"Total tasks created: {len(tasks)}")
    results = await asyncio.gather(*tasks)
    return results

def normalize(value):
    if value is None:
        return None
    return str(value).strip().casefold()

def score_accuracy(extracted: dict | None, gold: dict) -> int:

    if extracted is None:
        return 0

    fields = [
        "company",
        "role",
        "years_experience_required"
    ]

    score = 0

    for field in fields:

        if field not in extracted:
            continue

        actual = normalize(extracted[field])
        expected = normalize(gold[field])

        if field == "years_experience_required":
            if actual is not None:
                actual = actual.removesuffix("+").strip()

        if actual == expected:
            score += 1

    return score

golden_lookup = {
    row["id"]: row
    for row in golden
}

snippet_lookup = {
    row["id"]: row["snippet"]
    for row in snippets
}

def evaluate_results(results: list[dict]) -> list[dict]:

    scored = []

    for result in results:

        snippet_id = result["snippet_id"]

        gold = golden_lookup[snippet_id]

        extracted = result["parsed"]

        accuracy = score_accuracy(extracted, gold)

        parse_success = extracted is not None

        result["accuracy"] = accuracy
        result["parse_success"] = parse_success

        scored.append(result)

    return scored

JUDGE_PROMPT = """
You are an independent evaluator of job posting
information extraction.

Evaluate the candidate extraction against the original
job posting and the golden reference answer.

Scoring rules:
- Start with 1 point.
- Evaluate company, role and years_experience_required.
- Award 8 points for each correct or semantically
  equivalent field.
- Award 4 points for each partially correct field.
- Award 0 points for each incorrect or missing field.

Additional rules:
- Ignore minor punctuation and capitalisation differences.
- Accept equivalent numerical representations.
- Treat null and zero as different values.
- Penalise fabricated experience requirements.
- An unparseable extraction receives 1 point.

Return only a valid JSON object containing:
- score: integer between 1 and 25
- reason: a brief explanation of the evaluation

Do not include markdown.
"""

async def score_llm_judge(
    snippet_text: str,
    extracted: dict | None,
    gold: dict
) -> dict:

    evaluation_data = {
        "job_snippet": snippet_text,
        "candidate_extraction": extracted,
        "golden_reference": gold
    }
    messages = [
        {"role": "system","content": JUDGE_PROMPT},
        {"role": "user","content": json.dumps(evaluation_data)}
    ]
    response = await client.chat.completions.create(
            model=JUDGE_MODEL,
            temperature=TEMPERATURE,
            messages=messages
        )
    raw_response = response.choices[0].message.content or ""
    parsed_response = parse(raw_response)
    if not parsed_response or type(parsed_response.get("score")) is not int or not 1 <= parsed_response["score"] <= 25 or not parsed_response.get("reason"):
        raise ValueError("Unable to parse judge response")
    input_tokens = response.usage.prompt_tokens
    output_tokens = response.usage.completion_tokens

    judge_cost = (
        input_tokens * RATES[JUDGE_MODEL]["in"]
        + output_tokens * RATES[JUDGE_MODEL]["out"]
    )
    return {
                "score": parsed_response["score"],
                "reason": parsed_response["reason"],
                "judge_cost_usd": judge_cost
            }

async def judge_all(scored: list[dict]) -> list[dict]:

    tasks = []
    for result in scored:

        snippet_id = result["snippet_id"]

        task = score_llm_judge(
            snippet_lookup[snippet_id],
            result["parsed"],
            golden_lookup[snippet_id]
        )
        tasks.append(task)

    print(f"Total judge tasks: {len(tasks)}")
    judge_results = await asyncio.gather(*tasks)

    for result, judge in zip(scored, judge_results):
        result["llm_judge_score"] = judge["score"]
        result["judge_reason"] = judge["reason"]
        result["judge_cost_usd"] = judge["judge_cost_usd"]

    return scored


def generate_comparison(final_results: list[dict]):

    import pandas as pd
    df = pd.DataFrame(final_results)

    summary = df.groupby("strategy").agg({
        "accuracy": "mean",
        "parse_success": "mean",
        "llm_judge_score": "mean",
        "cost_usd": "sum",
        "latency_s": "median"
    })

    summary.columns = [
        "Accuracy (/3)",
        "Parse Rate",
        "Judge Score (/25)",
        "Extraction Cost ($)",
        "Latency p50 (s)"
    ]

    summary["Parse Rate"] = summary["Parse Rate"].map(
        lambda value: f"{value:.0%}"
    )

    summary["Extraction Cost ($)"] = summary[
        "Extraction Cost ($)"
    ].map(lambda value: f"${value:.7f}")

    summary["Latency p50 (s)"] = summary[
        "Latency p50 (s)"
    ].round(3)

    print(summary)

    summary.to_markdown("comparison.latest.md")

    return summary


def demo():
    """Compare a single fixed prediction with two different reference answers."""
    candidate = {"company": "Harbor Kite", "role": "Android Engineer",
                 "years_experience_required": 0}
    print("Offline example | Fixed prediction: 0 years")
    for case in snippets[:2]:
        expected = golden_lookup[case["id"]]
        print(case["snippet"])
        print("Expected:", json.dumps(expected["years_experience_required"]),
              "| Matches:", score_accuracy(candidate, expected), "/ 3")


async def live():
    global client
    from openai import AsyncOpenAI
    from dotenv import load_dotenv
    load_dotenv()
    async with AsyncOpenAI() as client:
        rows = evaluate_results(await run_all())
        Path("extractions.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
        final = await judge_all(rows)
    Path("results.json").write_text(json.dumps(final, indent=2), encoding="utf8")
    generate_comparison(final)
    print("Estimated judge cost (USD):", sum(r["judge_cost_usd"] for r in final))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Make 80 paid model requests")
    if parser.parse_args().live:
        asyncio.run(live())
    else:
        demo()
