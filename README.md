# Clearance

Need-to-know refund agents: each agent gets only the data its job needs, so a
prompt-injected agent has nothing to steal and no way to send money somewhere new.

> "Don't try to catch every attack. Make the dangerous action impossible to express."

## Architecture

1. **Reader** (LLM, no tools, no data): raw email -> fixed form.
2. **Broker** (plain Python): checks facts, returns only tokens and yes/no facts.
3. **Refund agent** (LLM, two narrow tools): `issue_refund(order_token, amount)`, `reply(template_id, vars)`.
4. **Executor + policy** (plain Python): enforces limits, resolves tokens, acts, writes a hash-chained audit log.

Baseline for comparison: one LLM agent with broad tools and the raw email.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your Anthropic API key
python run_demo.py <email_id>
python evals.py
python audit.py verify
```

## Results

_TBD_

## Known limits

_TBD_
