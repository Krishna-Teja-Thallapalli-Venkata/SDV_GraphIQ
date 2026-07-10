# SDV-GraphIQ Demo Walkthrough

For the LTTS Hackathon 2026 — 5-minute live demo script.

## Demo Flow (3 key segments)

### Segment 1: CLI Pipeline (1 min)

Run this in a terminal to show the end-to-end detection pipeline:

```bash
# Step 1: Parse multi-format configs → 9 services from 5 file formats
python src/parser/run.py samples/ --output /tmp/services.json

# Step 2: Analyze → 10 issues with severity + confidence
python src/analyze.py /tmp/services.json --output /tmp/issues.json

# Step 3: CI Gate → BLOCKED (exit code 1) — 10 blocking T1/T3 issues
python src/gate.py /tmp/issues.json --block-tiers T1,T3
```

**Key talking points:**
- "5 config formats parsed in one pass — Bazel BUILD, Kanto JSON, Kuksa YAML, docker-compose, systemd"
- "4 issue types detected automatically"
- "CI gate blocks the pipeline — no bad configs reach production"

### Segment 2: Policy Tiers + Override (1 min)

```bash
# Show tier assignment details
python src/gate.py /tmp/issues.json --block-tiers T1 --override
# → "Override flag set — exiting 0"

# Custom blocking tiers
python src/gate.py /tmp/issues.json --block-tiers T1,T3
# → "CI BLOCKED — 10 issue(s) in blocking tiers T1,T3"
```

**Key talking points:**
- "T1 = HIGH severity → blocks CI. T3 = MEDIUM → also blocks"
- "Override flag for emergency bypass (logged for audit)"
- "Tiers configurable per project — `--block-tiers T1` for lenient gate"

### Segment 3: Web UI + Feedback Loop (2 min)

```bash
# Start the server
python src/api/server.py 8000
```

Open `http://localhost:8000` in a browser.

**Show:**
1. **Service graph** — force-directed layout with color-coded tiers (red = T1 blocking)
2. **Issue panel** — scroll through issues, highlight severity badges
3. **Confirm/Reject buttons** — click "Confirm" on a `missing-service` issue
4. **Gate status bar** — shows "CI BLOCKED" with Override button
5. **Filter** — click T1 only, T3 only, All

**API verification (backup terminal):**

```bash
# Check feedback was recorded
curl -s http://localhost:8000/api/feedback | python -m json.tool

# Check gate status
curl -s http://localhost:8000/api/gate | python -m json.tool

# Override from API
curl -s -X POST http://localhost:8000/api/override
```

**Key talking points:**
- "Zero dependencies — pure stdlib HTTP server + vanilla HTML/JS"
- "Feedback loop closes the gap between detection and real-world validation"
- "Engineers confirm or reject issues → data feeds back into confidence model"

## Presentation Tips

1. **Start with the problem**: "SDV workspaces have 5+ config formats — tracking cross-service dependencies is impossible manually"
2. **Show the graph first**: Visual impact grabs attention
3. **Then run CLI**: Shows the engineering rigor behind the UI
4. **End with feedback loop**: Shows the system learns from human input
5. **Mention the CI Action**: "This runs automatically on every PR — comment posted with results"

## Judging Criteria Mapping

| Criterion | How SDV-GraphIQ addresses it |
|---|---|
| Innovation | Multi-format parser + rule engine for SDV-specific dependency validation |
| Technical complexity | Zero-dependency architecture, multi-signal confidence, policy tiers |
| Practicality | Works with real SDV configs, CI-integrated, feedback loop |
| Presentation | Clear CLI + Web UI demo, force-directed graph visualization |
| SDV relevance | Directly addresses config management complexity in Eclipse SDV |
