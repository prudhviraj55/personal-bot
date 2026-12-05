PY=.venv/bin/python
.PHONY: run tunnel test triage
run:      ## bind to localhost only
	$(PY) -m uvicorn app.main:app --host 127.0.0.1 --port 8000
tunnel:   ## dev tunnel; see README for a named tunnel
	cloudflared tunnel --url http://localhost:8000
test:
	$(PY) -m pytest -q
triage:
	$(PY) -m app.cli triage
