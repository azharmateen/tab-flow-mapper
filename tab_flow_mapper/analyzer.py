"""Analyze focus flow: detect traps, order violations, missing indicators."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .rules import FocusRuleEngine, Severity, Violation
from .scanner import FocusElement, ScanResult


@dataclass
class AnalysisResult:
    """Complete analysis of a page's keyboard accessibility."""

    url: str
    title: str
    # Focus flow summary
    total_focusable: int
    total_reached: int
    coverage_pct: float
    # Tab order
    focus_order: list[FocusElement]
    # Violations
    violations: list[Violation]
    errors: int = 0
    warnings: int = 0
    infos: int = 0
    # Computed
    has_skip_link: bool = False
    has_keyboard_trap: bool = False
    focus_visible_pct: float = 0.0
    # Pass/fail
    passed: bool = True

    @property
    def score(self) -> int:
        """Accessibility score 0-100."""
        if self.total_focusable == 0:
            return 100

        score = 100
        # Deduct for errors (-15 each)
        score -= self.errors * 15
        # Deduct for warnings (-5 each)
        score -= self.warnings * 5
        # Bonus for coverage
        if self.coverage_pct < 80:
            score -= int((80 - self.coverage_pct) * 0.5)
        # Keyboard trap is critical
        if self.has_keyboard_trap:
            score -= 30

        return max(0, min(100, score))


class FocusAnalyzer:
    """Analyze scan results for accessibility issues."""

    def __init__(self) -> None:
        self.rule_engine = FocusRuleEngine()

    def analyze(self, scan_result: ScanResult) -> AnalysisResult:
        """Run full analysis on a scan result."""
        violations = self.rule_engine.evaluate(scan_result)

        errors = sum(1 for v in violations if v.severity == Severity.ERROR)
        warnings = sum(1 for v in violations if v.severity == Severity.WARNING)
        infos = sum(1 for v in violations if v.severity == Severity.INFO)

        total_reached = len(scan_result.focus_order)
        coverage = (
            (total_reached / scan_result.total_focusable * 100)
            if scan_result.total_focusable > 0
            else 100
        )

        # Check specific conditions
        has_skip_link = False
        if scan_result.focus_order:
            first = scan_result.focus_order[0]
            has_skip_link = (
                first.tag == "a"
                and ("skip" in first.text.lower() or first.href.startswith("#"))
            )

        has_trap = any(v.rule_id == "2.1.2" for v in violations)

        focus_visible_count = sum(
            1 for e in scan_result.focus_order if e.has_focus_visible
        )
        focus_visible_pct = (
            (focus_visible_count / total_reached * 100) if total_reached > 0 else 100
        )

        return AnalysisResult(
            url=scan_result.url,
            title=scan_result.title,
            total_focusable=scan_result.total_focusable,
            total_reached=total_reached,
            coverage_pct=coverage,
            focus_order=scan_result.focus_order,
            violations=violations,
            errors=errors,
            warnings=warnings,
            infos=infos,
            has_skip_link=has_skip_link,
            has_keyboard_trap=has_trap,
            focus_visible_pct=focus_visible_pct,
            passed=errors == 0,
        )
