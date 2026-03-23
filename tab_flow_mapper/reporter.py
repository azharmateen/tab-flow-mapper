"""Reports: terminal summary, JSON, HTML (with visualization), SARIF for CI."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from rich.console import Console
from rich.table import Table

from .analyzer import AnalysisResult
from .rules import Severity
from .visualizer import generate_html_visualization


class Reporter:
    """Generate reports in various formats from analysis results."""

    def __init__(self, analysis: AnalysisResult, screenshot_b64: str = "") -> None:
        self.analysis = analysis
        self.screenshot_b64 = screenshot_b64

    def terminal(self) -> None:
        """Print a rich terminal summary."""
        console = Console()
        a = self.analysis

        # Score header
        score_style = "bold green" if a.passed else "bold red"
        console.print(f"\n  [bold]Focus Flow Scan: {a.url}[/bold]")
        console.print(f"  Score: [{score_style}]{a.score}/100[/{score_style}]")
        console.print()

        # Summary table
        summary = Table(title="Summary")
        summary.add_column("Metric", style="bold")
        summary.add_column("Value")
        summary.add_row("Page Title", a.title or "(untitled)")
        summary.add_row("Total Focusable", str(a.total_focusable))
        summary.add_row("Reached by Tab", str(a.total_reached))
        summary.add_row("Coverage", f"{a.coverage_pct:.0f}%")
        summary.add_row("Focus Visible", f"{a.focus_visible_pct:.0f}%")
        summary.add_row("Skip Link", "[green]Yes[/green]" if a.has_skip_link else "[red]No[/red]")
        summary.add_row("Keyboard Trap", "[red]Yes[/red]" if a.has_keyboard_trap else "[green]No[/green]")
        console.print(summary)
        console.print()

        # Violations
        if a.violations:
            viol_table = Table(title=f"Violations ({len(a.violations)})")
            viol_table.add_column("Severity", width=8)
            viol_table.add_column("Rule", width=12)
            viol_table.add_column("Message")

            for v in a.violations:
                sev_style = {
                    Severity.ERROR: "bold red",
                    Severity.WARNING: "yellow",
                    Severity.INFO: "blue",
                }.get(v.severity, "white")

                viol_table.add_row(
                    f"[{sev_style}]{v.severity.value.upper()}[/{sev_style}]",
                    v.rule_id,
                    v.message[:120],
                )

            console.print(viol_table)
        else:
            console.print("[green]  No violations found![/green]")

        console.print()

        # Tab order list
        if a.focus_order:
            order_table = Table(title=f"Tab Order ({len(a.focus_order)} elements)")
            order_table.add_column("#", width=4, justify="right")
            order_table.add_column("Tag", width=10)
            order_table.add_column("ID/Class", width=20)
            order_table.add_column("Text", width=30)
            order_table.add_column("Focus Visible", width=8, justify="center")
            order_table.add_column("Position", width=15)

            for i, elem in enumerate(a.focus_order[:30]):
                label = elem.id or (".".join(elem.classes[:2]) if elem.classes else "")
                text = elem.text[:28] or elem.aria_label[:28]
                vis = "[green]Yes[/green]" if elem.has_focus_visible else "[red]No[/red]"
                pos = f"({elem.x:.0f}, {elem.y:.0f})"

                order_table.add_row(
                    str(i + 1), elem.tag, label[:18], text, vis, pos
                )

            if len(a.focus_order) > 30:
                order_table.add_row("...", "", "", f"({len(a.focus_order) - 30} more)", "", "")

            console.print(order_table)

    def to_json(self, output_path: str) -> str:
        """Export analysis as JSON."""
        a = self.analysis
        data = {
            "url": a.url,
            "title": a.title,
            "score": a.score,
            "passed": a.passed,
            "summary": {
                "total_focusable": a.total_focusable,
                "total_reached": a.total_reached,
                "coverage_pct": round(a.coverage_pct, 1),
                "focus_visible_pct": round(a.focus_visible_pct, 1),
                "has_skip_link": a.has_skip_link,
                "has_keyboard_trap": a.has_keyboard_trap,
            },
            "violations": [
                {
                    "rule_id": v.rule_id,
                    "rule_name": v.rule_name,
                    "severity": v.severity.value,
                    "message": v.message,
                    "wcag_criterion": v.wcag_criterion,
                    "help_url": v.help_url,
                    "element": {
                        "tag": v.element.tag,
                        "id": v.element.id,
                        "text": v.element.text[:100],
                        "selector": v.element.selector,
                    }
                    if v.element
                    else None,
                }
                for v in a.violations
            ],
            "focus_order": [
                {
                    "index": e.index,
                    "tag": e.tag,
                    "id": e.id,
                    "text": e.text[:100],
                    "role": e.role,
                    "tabindex": e.tabindex,
                    "position": {"x": e.x, "y": e.y, "width": e.width, "height": e.height},
                    "has_focus_visible": e.has_focus_visible,
                    "dom_index": e.dom_index,
                }
                for e in a.focus_order
            ],
            "timestamp": time.time(),
        }

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(data, f, indent=2)
        return output_path

    def to_html(self, output_path: str) -> str:
        """Generate interactive HTML report with visualization."""
        return generate_html_visualization(
            self.analysis,
            screenshot_base64=self.screenshot_b64,
            output_path=output_path,
        )

    def to_sarif(self, output_path: str) -> str:
        """Export as SARIF format for CI integration (GitHub Code Scanning, etc)."""
        a = self.analysis

        rules = {}
        results = []

        for v in a.violations:
            rule_id = f"tab-flow-mapper/{v.rule_id}"

            if rule_id not in rules:
                rules[rule_id] = {
                    "id": rule_id,
                    "name": v.rule_name.replace(" ", ""),
                    "shortDescription": {"text": v.rule_name},
                    "helpUri": v.help_url or "",
                    "properties": {
                        "tags": ["accessibility", "wcag21"],
                    },
                }

            level_map = {
                Severity.ERROR: "error",
                Severity.WARNING: "warning",
                Severity.INFO: "note",
            }

            result: dict[str, Any] = {
                "ruleId": rule_id,
                "level": level_map.get(v.severity, "warning"),
                "message": {"text": v.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": a.url},
                        },
                        "logicalLocations": [
                            {
                                "name": v.element.selector if v.element else a.url,
                                "kind": "element",
                            }
                        ],
                    }
                ],
            }

            if v.element:
                result["properties"] = {
                    "element_tag": v.element.tag,
                    "element_id": v.element.id,
                    "element_text": v.element.text[:100],
                }

            results.append(result)

        sarif = {
            "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "tab-flow-mapper",
                            "version": "0.1.0",
                            "informationUri": "https://github.com/tab-flow-mapper/tab-flow-mapper",
                            "rules": list(rules.values()),
                        }
                    },
                    "results": results,
                }
            ],
        }

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(sarif, f, indent=2)
        return output_path
