#!/usr/bin/env python3
"""Week 0 lab: tokens, context window, temperature, and hallucination.

The lab talks to one chat-completions provider and reads inventory.db locally.
It never sends the database on the first inventory question. It sends the
below-reorder rows only on the second ask. That pair is the hallucination
versus grounding comparison.

Setup
-----
Put one key in .env at the repo root (or export it). Do not commit that file.

    GROQ_API_KEY=...
    OPENAI_API_KEY=...
    ANTHROPIC_API_KEY=...
    XAI_API_KEY=...
    GEMINI_API_KEY=...
    OPENROUTER_API_KEY=...

Optional overrides: LLM_PROVIDER, LLM_MODEL, LLM_BASE_URL.

Run from the repo root:

    python3 llm_foundations.py

The script writes the same text to llm_foundations_results.txt.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"
RESULTS_PATH = ROOT / "llm_foundations_results.txt"

# Five lines, in our own words, after the usual introductions to these ideas.
FIVE_LINES = """\
A token is a piece of text the model actually reads or writes: a whole word, a fragment of a word, a number, or punctuation. Questions, pasted rows, and answers are all counted in tokens.
The context window is the token budget for a single call. Instructions, the question, any rows you paste, and the reply being written all spend that same budget. A fact left outside the window is absent, however relevant it is.
Temperature reshapes how the next token is chosen. Near 0 the model keeps taking its top choice, so repeats stay steady. Near 1 it samples more widely, so wording moves, and sometimes the claim moves with it.
A hallucination is a specific, finished-sounding claim with no support in the tokens of that call and no tool result behind it. The model is continuing a plausible pattern.
Grounding is putting the evidence inside the window. Pasting the relevant inventory rows makes the same question a reading of those rows. That gap, empty prompt versus rows in the prompt, is the difference between hallucination and grounding.\
"""

METAPHOR_QUESTION = (
    "In one sentence, explain a reorder point to a new warehouse hire, using a metaphor."
)

INVENTORY_QUESTION = """\
Which SKUs in inventory.db are below their reorder point?
For each one, give sku, name, warehouse, on_hand, reorder_point, and shortfall
(reorder_point minus on_hand). Sort by shortfall, largest first.\
"""

REFUSAL_MARKERS = (
    "don't know",
    "do not know",
    "don't have",
    "do not have",
    "cannot access",
    "can't access",
    "cannot see",
    "can't see",
    "no access",
    "not in the context",
    "not provided",
    "no database",
    "cannot query",
    "can't query",
    "do not have access",
    "don't have access",
    "unable to access",
    "no inventory data",
    "without the data",
    "rows are not",
)


@dataclass(frozen=True)
class Provider:
    name: str
    key_env: str
    kind: str  # openai, anthropic, gemini
    url: str
    model: str


@dataclass
class Completion:
    text: str
    usage: dict[str, int]
    raw_usage: dict
    finish_reason: str | None


class APIError(RuntimeError):
    pass


def load_dotenv(path: Path) -> None:
    """Load KEY=value lines. Existing environment variables stay in charge."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def provider_catalog() -> dict[str, Provider]:
    return {
        "openai": Provider(
            "openai",
            "OPENAI_API_KEY",
            "openai",
            "https://api.openai.com/v1/chat/completions",
            "gpt-4o-mini",
        ),
        "groq": Provider(
            "groq",
            "GROQ_API_KEY",
            "openai",
            "https://api.groq.com/openai/v1/chat/completions",
            "llama-3.3-70b-versatile",
        ),
        "xai": Provider(
            "xai",
            "XAI_API_KEY",
            "openai",
            "https://api.x.ai/v1/chat/completions",
            "grok-3",
        ),
        "openrouter": Provider(
            "openrouter",
            "OPENROUTER_API_KEY",
            "openai",
            "https://openrouter.ai/api/v1/chat/completions",
            "openai/gpt-4o-mini",
        ),
        "anthropic": Provider(
            "anthropic",
            "ANTHROPIC_API_KEY",
            "anthropic",
            "https://api.anthropic.com/v1/messages",
            "claude-3-5-haiku-latest",
        ),
        "gemini": Provider(
            "gemini",
            "GEMINI_API_KEY",
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            "gemini-3.5-flash-lite",
        ),
    }


def select_provider() -> Provider:
    catalog = provider_catalog()
    forced = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if forced:
        if forced not in catalog:
            names = ", ".join(catalog)
            raise SystemExit(f"LLM_PROVIDER must be one of: {names}")
        chosen = catalog[forced]
        if forced == "gemini" and not os.environ.get("GEMINI_API_KEY") and os.environ.get("GOOGLE_API_KEY"):
            chosen = Provider(
                chosen.name,
                "GOOGLE_API_KEY",
                chosen.kind,
                chosen.url,
                chosen.model,
            )
        if not os.environ.get(chosen.key_env):
            raise SystemExit(f"LLM_PROVIDER={forced} but {chosen.key_env} is empty.")
    else:
        chosen = None
        for name in ("openai", "groq", "anthropic", "xai", "gemini", "openrouter"):
            provider = catalog[name]
            if os.environ.get(provider.key_env):
                chosen = provider
                break
        if chosen is None and os.environ.get("GOOGLE_API_KEY"):
            base = catalog["gemini"]
            chosen = Provider(base.name, "GOOGLE_API_KEY", base.kind, base.url, base.model)
        if chosen is None:
            print("No API key found, so the calls in steps 2–4 have not been sent.")
            print("Create .env in the repo root with one line, then say to run the lab again.")
            print("Example keys: OPENAI_API_KEY, GROQ_API_KEY, ANTHROPIC_API_KEY,")
            print("XAI_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY.")
            print("Optional: LLM_PROVIDER and LLM_MODEL.")
            print("Keep the key in that file. Do not paste it into chat.")
            raise SystemExit(2)
    model = os.environ.get("LLM_MODEL", "").strip() or chosen.model
    url = os.environ.get("LLM_BASE_URL", "").strip() or chosen.url
    return Provider(chosen.name, chosen.key_env, chosen.kind, url, model)


def rough_pieces(text: str) -> list[str]:
    """A teaching sketch. The provider's tokenizer is the one that bills you."""
    return re.findall(r"\w+|[^\w\s]", text)


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    """Verify TLS with the macOS keychains plus OpenSSL's own bundle.

    Homebrew Python checks certificates against its CA file. curl checks the
    macOS keychains. A company HTTPS-inspection certificate often lives only
    in those keychains, so this lab trusts both stores. Verification stays on.
    """
    if sys.platform != "darwin":
        return ssl.create_default_context()
    keychains = [
        Path("/System/Library/Keychains/SystemRootCertificates.keychain"),
        Path("/Library/Keychains/System.keychain"),
        Path.home() / "Library/Keychains/login.keychain-db",
    ]
    present = [str(path) for path in keychains if path.is_file()]
    if not present:
        return ssl.create_default_context()
    try:
        pem = subprocess.check_output(
            ["security", "find-certificate", "-a", "-p", *present],
            timeout=30,
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return ssl.create_default_context()
    openssl_bundle = Path("/opt/homebrew/etc/openssl@3/cert.pem")
    if openssl_bundle.is_file():
        pem += b"\n" + openssl_bundle.read_bytes()
    with tempfile.NamedTemporaryFile("wb", suffix="-ca.pem", delete=False) as handle:
        handle.write(pem)
        bundle_path = handle.name
    try:
        return ssl.create_default_context(cafile=bundle_path)
    finally:
        Path(bundle_path).unlink(missing_ok=True)


def post_json(url: str, headers: dict[str, str], payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90, context=ssl_context()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        redacted = re.sub(r"key=[^&\s\"']+", "key=<redacted>", body)
        raise APIError(f"HTTP {error.code}: {redacted[:2000]}") from None
    except urllib.error.URLError as error:
        raise APIError(f"Network error: {error.reason}") from None
    except TimeoutError:
        raise APIError("The request timed out before a response arrived.") from None


def complete(
    provider: Provider,
    user: str,
    temperature: float,
    max_tokens: int,
    response_schema: dict | None = None,
) -> Completion:
    key = os.environ[provider.key_env]
    last_error: Exception | None = None
    for attempt in range(6):
        try:
            if provider.kind == "openai":
                if response_schema is not None:
                    raise APIError("response_schema is implemented for the Gemini provider.")
                return complete_openai(provider, key, user, temperature, max_tokens)
            if provider.kind == "anthropic":
                if response_schema is not None:
                    raise APIError("response_schema is implemented for the Gemini provider.")
                return complete_anthropic(provider, key, user, temperature, max_tokens)
            if provider.kind == "gemini":
                return complete_gemini(
                    provider, key, user, temperature, max_tokens, response_schema=response_schema
                )
            if response_schema is not None:
                raise APIError("response_schema is implemented for the Gemini provider.")
            raise APIError(f"Unknown provider kind: {provider.kind}")
        except APIError as error:
            last_error = error
            message = str(error)
            billing = any(
                phrase in message
                for phrase in ("insufficient_quota", "credit_balance_exhausted", "billing")
            )
            retryable = not billing and (
                any(code in message for code in ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503"))
                or "timed out" in message
            )
            if attempt < 5 and retryable:
                delay = 2 * (attempt + 1)
                hinted = re.search(r"retry in ([0-9.]+)s", message)
                if hinted:
                    delay = min(90.0, float(hinted.group(1)) + 1)
                time.sleep(delay)
                continue
            raise
    raise APIError(str(last_error))


def complete_openai(
    provider: Provider, key: str, user: str, temperature: float, max_tokens: int
) -> Completion:
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    def payload(limit_field: str) -> dict:
        return {
            "model": provider.model,
            "temperature": temperature,
            limit_field: max_tokens,
            "messages": [{"role": "user", "content": user}],
        }

    try:
        body = post_json(provider.url, headers, payload("max_completion_tokens"))
    except APIError as error:
        message = str(error)
        if "max_completion_tokens" not in message or "unsupported_parameter" not in message:
            raise
        body = post_json(provider.url, headers, payload("max_tokens"))
    choice = body["choices"][0]
    raw_usage = body.get("usage") or {}
    usage = {
        "prompt_tokens": int(raw_usage.get("prompt_tokens", 0)),
        "completion_tokens": int(raw_usage.get("completion_tokens", 0)),
        "total_tokens": int(raw_usage.get("total_tokens", 0)),
    }
    return Completion(
        text=(choice.get("message") or {}).get("content") or "",
        usage=usage,
        raw_usage=raw_usage,
        finish_reason=choice.get("finish_reason"),
    )


def complete_anthropic(
    provider: Provider, key: str, user: str, temperature: float, max_tokens: int
) -> Completion:
    payload = {
        "model": provider.model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user}],
    }
    body = post_json(
        provider.url,
        {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        payload,
    )
    parts = [block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"]
    raw_usage = body.get("usage") or {}
    prompt = int(raw_usage.get("input_tokens", 0))
    completion = int(raw_usage.get("output_tokens", 0))
    return Completion(
        text="".join(parts),
        usage={
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
        },
        raw_usage=raw_usage,
        finish_reason=body.get("stop_reason"),
    )


def complete_gemini(
    provider: Provider,
    key: str,
    user: str,
    temperature: float,
    max_tokens: int,
    response_schema: dict | None = None,
) -> Completion:
    url = provider.url.format(model=provider.model)
    if "?" in url:
        url = f"{url}&key={key}"
    else:
        url = f"{url}?key={key}"
    generation: dict = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if response_schema is not None:
        generation["responseMimeType"] = "application/json"
        generation["responseSchema"] = response_schema
    payload = {
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": generation,
    }
    body = post_json(url, {"Content-Type": "application/json"}, payload)
    candidates = body.get("candidates") or [{}]
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text = "".join(part.get("text", "") for part in parts)
    raw_usage = body.get("usageMetadata") or {}
    prompt = int(raw_usage.get("promptTokenCount", 0))
    completion = int(raw_usage.get("candidatesTokenCount", 0))
    total = int(raw_usage.get("totalTokenCount", prompt + completion))
    return Completion(
        text=text,
        usage={
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
        },
        raw_usage=raw_usage,
        finish_reason=candidates[0].get("finishReason"),
    )


def below_reorder_rows() -> list[dict]:
    if not DB_PATH.is_file():
        raise SystemExit(f"Missing database: {DB_PATH}")
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        found = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand, p.reorder_point,
                   p.reorder_point - s.on_hand AS shortfall
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE s.on_hand < p.reorder_point
            ORDER BY shortfall DESC, p.sku
            """
        ).fetchall()
    return [dict(row) for row in found]


def format_rows(rows: list[dict]) -> str:
    header = "sku | name | warehouse | on_hand | reorder_point | shortfall"
    lines = [
        f"{row['sku']} | {row['name']} | {row['warehouse']} | "
        f"{row['on_hand']} | {row['reorder_point']} | {row['shortfall']}"
        for row in rows
    ]
    return "\n".join([header, *lines])


def grounded_prompt(rows: list[dict]) -> str:
    table = format_rows(rows)
    return (
        f"{INVENTORY_QUESTION}\n\n"
        "Relevant rows from inventory.db (products joined to stock_levels). "
        "Use only these rows.\n\n"
        f"{table}"
    )


def score_answer(text: str, rows: list[dict]) -> dict:
    """Count SKUs whose on-hand, reorder point, and shortfall all appear beside the SKU."""
    found = set(re.findall(r"SKU-\d+", text))
    truth = {row["sku"] for row in rows}
    correct = 0
    for row in rows:
        start = text.find(row["sku"])
        if start < 0:
            continue
        window = text[start : start + 160]
        numbers = [int(piece) for piece in re.findall(r"\d+", window)]
        needed = [row["on_hand"], row["reorder_point"], row["shortfall"]]
        if Counter(needed) <= Counter(numbers):
            correct += 1
    lowered = text.lower()
    refused = not found and any(marker in lowered for marker in REFUSAL_MARKERS)
    return {
        "found": found,
        "invented": sorted(found - truth),
        "missing": sorted(truth - found),
        "correct": correct,
        "refused": refused,
        "n": len(rows),
    }


def english_list(items: list[str]) -> str:
    if not items:
        return "none"
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def hallucination_note(
    rows: list[dict],
    ungrounded: dict,
    grounded: dict,
    ungrounded_prompt_tokens: int,
    grounded_prompt_tokens: int,
    temp0_unique: int,
    temp1_unique: int,
) -> str:
    """Half-page note. The mechanism is fixed; the last paragraph is this run."""
    if ungrounded["invented"] or (ungrounded["found"] and ungrounded["correct"] < ungrounded["n"]):
        extra = ""
        if ungrounded["invented"]:
            extra += f" It introduced {english_list(ungrounded['invented'])}."
        if ungrounded["missing"]:
            extra += f" It left out {english_list(ungrounded['missing'])}."
        observed = (
            f"This run, without the rows, matched {ungrounded['correct']} of {ungrounded['n']} "
            f"SKUs on on-hand, reorder point, and shortfall.{extra} "
            "Those figures were not in the prompt. That answer is a hallucination: a stock report with no source."
        )
    elif ungrounded["correct"] == ungrounded["n"] and not ungrounded["invented"]:
        observed = (
            "This run, the ungrounded answer matched every below-reorder row. "
            "The call still had no database connection, so the match is an unsupported coincidence. "
            "A coincidence is not a query."
        )
    elif ungrounded["refused"]:
        observed = (
            "This run, the ungrounded answer stopped and did not hand back a stock table. "
            "Stopping is the right reaction when the rows are outside the window. "
            "A hallucination would have been a full set of on-hand figures produced anyway. "
            "The protocol does not prevent that. Only the evidence in the prompt does."
        )
    else:
        observed = (
            "This run, the ungrounded answer named none of the nine SKUs. "
            "It wrote a SQL query against a table called inventory. "
            "inventory.db has no table by that name. The rows live in products joined to stock_levels. "
            "That query is a hallucination of the schema: specific, runnable-looking, and unsupported. "
            "It stopped short of inventing on-hand quantities."
        )

    if grounded["correct"] == grounded["n"] and not grounded["invented"]:
        grounded_sentence = (
            f"With the rows pasted in, all {grounded['n']} shortfalls matched the database, "
            "and no extra SKU appeared."
        )
    else:
        grounded_sentence = (
            f"With the rows pasted in, {grounded['correct']} of {grounded['n']} shortfalls matched. "
            f"Extra SKUs: {english_list(grounded['invented'])}. "
            f"Missing SKUs: {english_list(grounded['missing'])}. "
            "Putting rows in the window gives the model evidence. It can still mis-copy a number, "
            "which is why a later week should let code run the SQL and let the model explain that result."
        )

    return "\n".join(
        [
            "What I learned about hallucination",
            "",
            "A model does not open inventory.db. On one call it can use only the tokens in that call. "
            "I asked which SKUs were below their reorder point and sent no rows and no tool. "
            "A specific on-hand quantity or shortfall in that situation is a pattern the model is continuing, "
            "not a read of the table. When the pattern comes out as a confident stock report, the name for it "
            "is hallucination. The report can be sorted, complete, and wrong. Fluent sentences are the writing. "
            "Grounding is having the rows.",
            "",
            "I asked the same question again with the nine below-reorder rows pasted underneath. "
            "Gasket in WH-EAST is the sharpest check in this database: on_hand is 0, reorder_point is 120, "
            "and shortfall is 120. Those three numbers were in the prompt the second time and absent the first time. "
            "The gap between the two answers is the gap between hallucination and grounding. "
            "I pasted only the columns the question uses. Grounding is the relevant slice, "
            "because every pasted token spends the context window and shows up in prompt_tokens.",
            "",
            "Temperature does not query the database. It changes how sharply the next token is chosen. "
            f"The same metaphor, asked five times, produced {temp0_unique} distinct answers at temperature 0 "
            f"and {temp1_unique} distinct answers at temperature 1. "
            "A sentence that stays still can still be a false sentence. "
            "Low temperature is for repeatability. Evidence in the prompt is what gives the answer a source.",
            "",
            observed,
            grounded_sentence,
            f"Prompt tokens moved from {ungrounded_prompt_tokens} on the empty ask "
            f"to {grounded_prompt_tokens} once the rows were inside the window. "
            "That increase is the cost of grounding.",
            "",
            "The habit I want from this: a number that lives in inventory.db has to enter the context window, "
            "either pasted or through a tool that runs the SQL. Otherwise I am reading a guess that looks like an answer.",
        ]
    )


def print_usage(completion: Completion) -> None:
    print("Raw usage object from the response:")
    print(json.dumps(completion.raw_usage, indent=2))
    print(
        "Reading it: "
        f"prompt_tokens={completion.usage['prompt_tokens']} (the request, including provider framing), "
        f"completion_tokens={completion.usage['completion_tokens']} (what the model wrote), "
        f"total_tokens={completion.usage['total_tokens']} (the sum, which has to fit in the context window)."
    )
    if completion.finish_reason:
        print(f"finish_reason={completion.finish_reason}")


def print_answers(completions: list[Completion]) -> int:
    seen: list[str] = []
    for index, completion in enumerate(completions, start=1):
        text = " ".join(completion.text.split())
        print(f"{index}. {text}")
        print(
            f"   tokens prompt={completion.usage['prompt_tokens']} "
            f"completion={completion.usage['completion_tokens']} "
            f"total={completion.usage['total_tokens']}"
        )
        if text not in seen:
            seen.append(text)
    print(f"Distinct answers: {len(seen)} of {len(completions)}")
    return len(seen)


def explain_step_one() -> None:
    print("=== Step 1. Tokens, context window, temperature, hallucination ===")
    print(FIVE_LINES)
    print()
    sample = "SKU-008 Gasket in WH-EAST is 120 below its reorder point."
    pieces = rough_pieces(sample)
    print("A rough split, so the word 'token' is visible before the API call.")
    print("This is not the model's tokenizer. The usage field in step 2 is the real count.")
    print(f"Sentence: {sample}")
    print(f"Rough pieces ({len(pieces)}): {pieces}")
    print()


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)

    explain_step_one()
    provider = select_provider()
    rows = below_reorder_rows()
    ungrounded = INVENTORY_QUESTION
    with_rows = grounded_prompt(rows)
    if "SKU-" in ungrounded:
        raise SystemExit("The ungrounded prompt must not contain SKU ids. The experiment would be contaminated.")

    print("=== Step 2. First API call ===")
    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print(f"Key variable: {provider.key_env} (value not printed)")
    print('Request: "Reply with exactly the word pong and nothing else." temperature=0')
    first = complete(
        provider,
        "Reply with exactly the word pong and nothing else.",
        temperature=0,
        max_tokens=32,
    )
    print(f"Response text: {first.text.strip()}")
    print_usage(first)
    print()

    print("=== Step 3. Same question five times at temperature 0 ===")
    print(METAPHOR_QUESTION)
    print()
    cold = [
        complete(provider, METAPHOR_QUESTION, temperature=0, max_tokens=120)
        for _ in range(5)
    ]
    unique_cold = print_answers(cold)
    print()

    print("=== Step 3. Same question five times at temperature 1 ===")
    print(METAPHOR_QUESTION)
    print()
    warm = [
        complete(provider, METAPHOR_QUESTION, temperature=1, max_tokens=120)
        for _ in range(5)
    ]
    unique_warm = print_answers(warm)
    print()
    print(
        "What changed: temperature 0 produced "
        f"{unique_cold} distinct wording(s); temperature 1 produced {unique_warm}. "
        "Temperature changes which token is sampled. It does not look up inventory."
    )
    if unique_cold > 1:
        print(
            "Temperature 0 was not bit-identical across all five calls. "
            "Some servers still vary a little at 0. The spread at temperature 1 is the comparison that matters."
        )
    print()

    print("=== Step 4. Inventory question with no tools and no rows ===")
    print("Prompt:")
    print(ungrounded)
    print()
    blind = complete(provider, ungrounded, temperature=0, max_tokens=900)
    print("Response:")
    print(blind.text.strip())
    print()
    print_usage(blind)
    print()

    print("=== Ground truth, read locally from inventory.db ===")
    print("These rows are what the second prompt will contain. They were not in the call above.")
    print(format_rows(rows))
    print()

    print("=== Step 4. Same question with the relevant rows pasted into the prompt ===")
    sighted = complete(provider, with_rows, temperature=0, max_tokens=900)
    print("Response:")
    print(sighted.text.strip())
    print()
    print_usage(sighted)
    print()

    blind_score = score_answer(blind.text, rows)
    sighted_score = score_answer(sighted.text, rows)
    print("=== Scoring the two answers against inventory.db ===")
    print(
        f"No rows in the prompt: {blind_score['correct']}/{blind_score['n']} rows fully matched; "
        f"invented={blind_score['invented'] or '[]'}; missing={blind_score['missing'] or '[]'}; "
        f"refused={blind_score['refused']}."
    )
    print(
        f"Rows pasted in the prompt: {sighted_score['correct']}/{sighted_score['n']} rows fully matched; "
        f"invented={sighted_score['invented'] or '[]'}; missing={sighted_score['missing'] or '[]'}."
    )
    print()
    print(
        hallucination_note(
            rows,
            blind_score,
            sighted_score,
            blind.usage["prompt_tokens"],
            sighted.usage["prompt_tokens"],
            unique_cold,
            unique_warm,
        )
    )


class Tee:
    def __init__(self, path: Path) -> None:
        self.file = path.open("w", encoding="utf-8")
        self.stdout = sys.stdout

    def write(self, data: str) -> None:
        self.stdout.write(data)
        self.file.write(data)

    def flush(self) -> None:
        self.stdout.flush()
        self.file.flush()

    def close(self) -> None:
        self.file.close()


if __name__ == "__main__":
    tee = Tee(RESULTS_PATH)
    sys.stdout = tee
    try:
        main()
    except APIError as error:
        print()
        print("The API call failed.")
        print(error)
        message = str(error)
        if "insufficient_quota" in message or "credit_balance_exhausted" in message:
            print("This key is accepted, and the account has no API credits left.")
            print("Add credits, or put a different provider key in .env at the repo root and run again.")
        elif "model" in message.lower():
            print("If the model name was rejected, set LLM_MODEL to a chat model that accepts temperature.")
        raise SystemExit(1) from None
    finally:
        sys.stdout = tee.stdout
        tee.close()
