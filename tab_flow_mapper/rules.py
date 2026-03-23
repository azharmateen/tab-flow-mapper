"""A11y rules: WCAG 2.1 focus-related success criteria."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from .scanner import FocusElement, ScanResult


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class RuleId(str, Enum):
    KEYBOARD_TRAP = "2.1.2"
    FOCUS_ORDER = "2.4.3"
    FOCUS_VISIBLE = "2.4.7"
    KEYBOARD_ACCESS = "2.1.1"
    SKIP_LINK = "skip-link"
    TABINDEX_POSITIVE = "tabindex-positive"
    FOCUS_OFFSCREEN = "focus-offscreen"


@dataclass
class Violation:
    """A single accessibility violation."""

    rule_id: str
    rule_name: str
    severity: Severity
    message: str
    element: FocusElement | None = None
    wcag_criterion: str = ""
    help_url: str = ""


WCAG_URLS = {
    "2.1.1": "https://www.w3.org/WAI/WCAG21/Understanding/keyboard.html",
    "2.1.2": "https://www.w3.org/WAI/WCAG21/Understanding/no-keyboard-trap.html",
    "2.4.3": "https://www.w3.org/WAI/WCAG21/Understanding/focus-order.html",
    "2.4.7": "https://www.w3.org/WAI/WCAG21/Understanding/focus-visible.html",
}


class FocusRuleEngine:
    """Evaluate WCAG focus-related rules against scan results."""

    def evaluate(self, result: ScanResult) -> list[Violation]:
        """Run all rules and return violations."""
        violations: list[Violation] = []

        violations.extend(self._check_keyboard_trap(result))
        violations.extend(self._check_focus_order(result))
        violations.extend(self._check_focus_visible(result))
        violations.extend(self._check_keyboard_access(result))
        violations.extend(self._check_skip_link(result))
        violations.extend(self._check_tabindex_positive(result))
        violations.extend(self._check_focus_offscreen(result))

        return violations

    def _check_keyboard_trap(self, result: ScanResult) -> list[Violation]:
        """WCAG 2.1.2: No Keyboard Trap.

        Detect if the same element appears multiple consecutive times
        (focus is trapped on it).
        """
        violations = []
        elements = result.focus_order

        for i in range(1, len(elements)):
            if elements[i].selector == elements[i - 1].selector:
                # Same element focused twice in a row
                consecutive = 2
                for j in range(i + 1, len(elements)):
                    if elements[j].selector == elements[i].selector:
                        consecutive += 1
                    else:
                        break

                if consecutive >= 3:
                    violations.append(
                        Violation(
                            rule_id=RuleId.KEYBOARD_TRAP.value,
                            rule_name="No Keyboard Trap",
                            severity=Severity.ERROR,
                            message=(
                                f"Keyboard trap detected: {elements[i].tag}"
                                f"{'#' + elements[i].id if elements[i].id else ''} "
                                f"received focus {consecutive} consecutive times. "
                                f"Users cannot Tab past this element."
                            ),
                            element=elements[i],
                            wcag_criterion="2.1.2",
                            help_url=WCAG_URLS["2.1.2"],
                        )
                    )
                    break  # One trap report is enough

        return violations

    def _check_focus_order(self, result: ScanResult) -> list[Violation]:
        """WCAG 2.4.3: Focus Order.

        Check if visual order (left-to-right, top-to-bottom) roughly matches
        tab order. Large jumps backwards suggest ordering issues.
        """
        violations = []
        elements = result.focus_order

        if len(elements) < 2:
            return violations

        # Check for significant backward jumps in visual position
        for i in range(1, len(elements)):
            prev = elements[i - 1]
            curr = elements[i]

            # Skip offscreen elements
            if curr.y < 0 or prev.y < 0:
                continue

            # A large backward jump (>200px up) may indicate focus order mismatch
            y_jump = prev.y - curr.y
            if y_jump > 200:
                violations.append(
                    Violation(
                        rule_id=RuleId.FOCUS_ORDER.value,
                        rule_name="Focus Order",
                        severity=Severity.WARNING,
                        message=(
                            f"Focus jumps backward ~{y_jump:.0f}px from "
                            f"'{prev.text[:30]}' ({prev.tag}) at y={prev.y:.0f} "
                            f"to '{curr.text[:30]}' ({curr.tag}) at y={curr.y:.0f}. "
                            f"This may confuse keyboard users."
                        ),
                        element=curr,
                        wcag_criterion="2.4.3",
                        help_url=WCAG_URLS["2.4.3"],
                    )
                )

        # Check DOM order vs tab order
        dom_indices = [e.dom_index for e in elements if e.dom_index >= 0]
        if dom_indices:
            inversions = sum(
                1
                for i in range(1, len(dom_indices))
                if dom_indices[i] < dom_indices[i - 1]
            )
            if inversions > len(dom_indices) * 0.3:
                violations.append(
                    Violation(
                        rule_id=RuleId.FOCUS_ORDER.value,
                        rule_name="Focus Order",
                        severity=Severity.WARNING,
                        message=(
                            f"Tab order significantly differs from DOM order: "
                            f"{inversions} order inversions out of {len(dom_indices)} elements. "
                            f"Consider adjusting DOM order or using tabindex carefully."
                        ),
                        wcag_criterion="2.4.3",
                        help_url=WCAG_URLS["2.4.3"],
                    )
                )

        return violations

    def _check_focus_visible(self, result: ScanResult) -> list[Violation]:
        """WCAG 2.4.7: Focus Visible.

        Check if elements have visible focus indicators.
        """
        violations = []

        no_visible = [e for e in result.focus_order if not e.has_focus_visible]

        if no_visible:
            # Report up to 5 specific elements
            for elem in no_visible[:5]:
                label = elem.text[:40] or elem.id or elem.selector
                violations.append(
                    Violation(
                        rule_id=RuleId.FOCUS_VISIBLE.value,
                        rule_name="Focus Visible",
                        severity=Severity.ERROR,
                        message=(
                            f"No visible focus indicator on {elem.tag} "
                            f"'{label}' (outline: {elem.outline_style}). "
                            f"Keyboard users cannot see which element is focused."
                        ),
                        element=elem,
                        wcag_criterion="2.4.7",
                        help_url=WCAG_URLS["2.4.7"],
                    )
                )

            if len(no_visible) > 5:
                violations.append(
                    Violation(
                        rule_id=RuleId.FOCUS_VISIBLE.value,
                        rule_name="Focus Visible",
                        severity=Severity.WARNING,
                        message=(
                            f"{len(no_visible) - 5} more elements lack visible focus indicators."
                        ),
                        wcag_criterion="2.4.7",
                        help_url=WCAG_URLS["2.4.7"],
                    )
                )

        return violations

    def _check_keyboard_access(self, result: ScanResult) -> list[Violation]:
        """WCAG 2.1.1: Keyboard.

        Check if all interactive elements are reachable via keyboard.
        """
        violations = []

        if result.total_focusable > 0 and len(result.focus_order) == 0:
            violations.append(
                Violation(
                    rule_id=RuleId.KEYBOARD_ACCESS.value,
                    rule_name="Keyboard Accessible",
                    severity=Severity.ERROR,
                    message=(
                        f"Page has {result.total_focusable} focusable elements but "
                        f"none received focus via Tab. Keyboard access is broken."
                    ),
                    wcag_criterion="2.1.1",
                    help_url=WCAG_URLS["2.1.1"],
                )
            )
        elif result.total_focusable > 0:
            reached_pct = len(result.focus_order) / result.total_focusable * 100
            if reached_pct < 80:
                violations.append(
                    Violation(
                        rule_id=RuleId.KEYBOARD_ACCESS.value,
                        rule_name="Keyboard Accessible",
                        severity=Severity.WARNING,
                        message=(
                            f"Only {len(result.focus_order)} of {result.total_focusable} "
                            f"focusable elements ({reached_pct:.0f}%) were reached by Tab. "
                            f"Some interactive elements may not be keyboard-accessible."
                        ),
                        wcag_criterion="2.1.1",
                        help_url=WCAG_URLS["2.1.1"],
                    )
                )

        return violations

    def _check_skip_link(self, result: ScanResult) -> list[Violation]:
        """Check for skip navigation link (best practice).

        The first focusable element should be a skip link to main content.
        """
        violations = []

        if result.focus_order:
            first = result.focus_order[0]
            is_skip = (
                first.tag == "a"
                and (
                    "skip" in first.text.lower()
                    or "skip" in first.aria_label.lower()
                    or (first.href and first.href.startswith("#"))
                )
            )
            if not is_skip:
                violations.append(
                    Violation(
                        rule_id=RuleId.SKIP_LINK.value,
                        rule_name="Skip Navigation Link",
                        severity=Severity.WARNING,
                        message=(
                            "No skip navigation link found as the first focusable element. "
                            "Adding a 'Skip to main content' link helps keyboard users "
                            "bypass repetitive navigation."
                        ),
                        wcag_criterion="2.4.1",
                    )
                )

        return violations

    def _check_tabindex_positive(self, result: ScanResult) -> list[Violation]:
        """Check for positive tabindex values (anti-pattern)."""
        violations = []

        positive_tabindex = [
            e for e in result.focus_order
            if e.tabindex and e.tabindex.isdigit() and int(e.tabindex) > 0
        ]

        for elem in positive_tabindex:
            violations.append(
                Violation(
                    rule_id=RuleId.TABINDEX_POSITIVE.value,
                    rule_name="Avoid Positive Tabindex",
                    severity=Severity.WARNING,
                    message=(
                        f"Element {elem.tag}{'#' + elem.id if elem.id else ''} "
                        f"has tabindex={elem.tabindex}. Positive tabindex values "
                        f"disrupt natural DOM order and make maintenance difficult."
                    ),
                    element=elem,
                )
            )

        return violations

    def _check_focus_offscreen(self, result: ScanResult) -> list[Violation]:
        """Check for elements that receive focus while offscreen."""
        violations = []

        for elem in result.focus_order:
            if (
                elem.x + elem.width < 0
                or elem.y + elem.height < 0
                or elem.x > result.viewport_width
                or elem.y > result.viewport_height
            ):
                # Skip elements that are likely skip links (intentionally offscreen)
                if "skip" in elem.text.lower() or "skip" in elem.aria_label.lower():
                    continue

                violations.append(
                    Violation(
                        rule_id=RuleId.FOCUS_OFFSCREEN.value,
                        rule_name="Focus Offscreen",
                        severity=Severity.INFO,
                        message=(
                            f"Element {elem.tag}{'#' + elem.id if elem.id else ''} "
                            f"receives focus at position ({elem.x:.0f}, {elem.y:.0f}) "
                            f"which is outside the viewport. This may confuse users."
                        ),
                        element=elem,
                    )
                )

        return violations
