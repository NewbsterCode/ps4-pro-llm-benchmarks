# inventory-extraction-v1

A small, original, domain-neutral structured-extraction task. Each case is one short synthetic message sent to an imaginary supply room. The model has to return the request as JSON with three fields. Anyone can run it: it needs no BotBrain code, no private data and no API key.

The cases, prompt, schema, answer key and scoring rules were written and hashed before either model saw them ([`MANIFEST.sha256`](MANIFEST.sha256)). The smoke-test messages in `smoke.jsonl` are separate from the test cases and were the only messages used to smoke-test the harness. The three worked examples in the prompt appear in neither set.

| file | contents |
|---|---|
| `cases.jsonl` | 60 test messages, with tags describing what each one tests |
| `answer-key.jsonl` | the expected `item`, `quantity` and `action` for each case, plus the item spellings that also count as correct |
| `prompt.json` | the system prompt, three worked examples, and the decoding settings |
| `schema.json` | the output schema (JSON Schema 2020-12, for reference; scoring uses the standard-library check in `scripts/phase2_scoring.py`) |
| `smoke.jsonl` | 6 smoke-test messages with their own expected answers; never scored as results |

## Fields

| field | value | null when |
|---|---|---|
| `action` | `order` (buy, order, reorder, send more, or a stated need for more), `cancel` (cancel an existing order), `return` (send items back), `check` (ask about stock, availability or delivery) | the message asks for nothing: a status update, a thank-you, or a request that is negated or withdrawn. **Then all three fields are null.** |
| `item` | the item the request is about, as written, without the quantity | the message does not name it ("Order 5 more.") |
| `quantity` | the number of units the request is for, as an integer, stated with digits or number words | it is not stated. "a", "the", "some" and "more" are not quantities. Order numbers, room numbers, dates, times, sizes and current stock levels are never the quantity |

If a request is negated and another is made instead, the other request is extracted. If the message corrects itself, the corrected value counts.

## Case mix

60 cases, tagged (a case can have more than one tag): missing quantity 18, incidental number 17, basic 9, negation 9, correction 7, missing item 5, no action 5, number word 4, stated need 3, quantity after the item 2. Expected actions: order 25, return 10, check 9, cancel 5, no action (all null) 11.

## Decoding

`temperature 0`, `seed 0`, `max_tokens 128` (a correct answer is about 20 tokens), streamed, prompt caching on. Output is **unconstrained**: no grammar or JSON schema is passed to the server, so the valid-JSON rate measures the model, not a decoder constraint.

## Scoring (fixed in advance)

Implemented in [`scripts/phase2_scoring.py`](../../scripts/phase2_scoring.py), which runs its own self-test.

1. **Allowed normalization of the reply:** strip surrounding whitespace, and remove one surrounding Markdown code fence (```` ``` ```` or ```` ```json ````). Nothing else; the scorer does not search for a JSON object inside other text.
2. **Valid JSON:** the remaining text parses as a JSON object.
3. **Schema-valid:** exactly the keys `item`, `quantity` and `action`. `item` is null or a nonempty string, `quantity` is null or a non-negative integer (not a string, float or boolean), and `action` is null or one of the four actions.
4. **Denominators:** every case counts in every rate. A reply that is malformed, truncated (hit `max_tokens`), schema-invalid, or a failed request scores all three fields wrong.
5. **Item match:** both null; or the prediction equals the gold item or a listed alternative after normalization (case-fold, collapse whitespace, drop one leading "a", "an" or "the", drop trailing `. , ; :`, and drop a final "s" on both sides).
6. **Quantity and action match** by exact equality.
7. **Whole-record exact accuracy:** all three fields match.
8. **Invented values,** counted per field on schema-valid replies:
   - *invented:* a non-null value where the answer key says null;
   - *ungrounded:* an item that does not appear in the message, or a quantity that does not appear in it as digits or a number word. This is reported separately, and a value can be both invented and ungrounded.
