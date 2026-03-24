# tab-flow-mapper

[![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-blue?logo=anthropic&logoColor=white)](https://claude.ai/code)


Run headless browser to map keyboard focus order and find accessibility traps.

Press Tab through your entire page automatically, recording every focused element, detecting keyboard traps, missing focus indicators, and focus order issues. Get a visual HTML report showing arrows between elements in tab order.

## Install

```bash
pip install tab-flow-mapper
playwright install chromium
```

## Quick Start

```bash
# Scan a page and print results
tab-flow-mapper scan http://localhost:3000

# Generate full HTML + JSON + SARIF reports
tab-flow-mapper scan http://localhost:3000 --format all

# CI-friendly audit (exit code 1 on failure)
tab-flow-mapper audit http://localhost:3000 --strict
```

## What It Checks

| WCAG Rule | ID | What |
|-----------|-----|------|
| 2.1.1 Keyboard | keyboard | All interactive elements reachable via Tab |
| 2.1.2 No Keyboard Trap | trap | Focus never gets stuck on an element |
| 2.4.3 Focus Order | order | Tab order matches visual layout |
| 2.4.7 Focus Visible | visible | Focused elements have visible indicator |

Plus:
- Skip navigation link detection
- Positive tabindex warnings
- Offscreen focus detection

## Reports

### Terminal
Color-coded summary with violations table and tab order listing.

### HTML
Interactive visualization with:
- Numbered markers on each focused element
- Arrows showing tab order flow
- Page screenshot as background
- Click any element to highlight it
- Violations panel with WCAG references

### JSON
Machine-readable report with full element details.

### SARIF
For CI integration with GitHub Code Scanning, VS Code SARIF Viewer, etc.

## CLI Commands

```bash
tab-flow-mapper scan URL      # Scan and report
tab-flow-mapper report URL    # Full report (all formats)
tab-flow-mapper audit URL     # CI audit (exit code on fail)
```

## Options

```
--format, -f     terminal|json|html|sarif|all
--output, -o     Output directory (default: reports/)
--max-tabs       Max Tab presses (default: 200)
--width          Viewport width (default: 1280)
--height         Viewport height (default: 720)
--wait           Seconds to wait after load (default: 2.0)
--headed         Show browser window
--strict         Fail on warnings too (audit only)
```

## CI Integration

```yaml
# GitHub Actions
- name: Accessibility Audit
  run: |
    pip install tab-flow-mapper
    playwright install chromium
    tab-flow-mapper audit http://localhost:3000 --strict
```

With SARIF upload:
```yaml
- name: Focus Flow Scan
  run: tab-flow-mapper scan http://localhost:3000 --format sarif -o results/

- name: Upload SARIF
  uses: github/codeql-action/upload-sarif@v2
  with:
    sarif_file: results/focus-flow.sarif
```

## License

MIT
