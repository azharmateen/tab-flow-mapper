"""Playwright-based scanner: press Tab repeatedly and record focus flow."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional

from playwright.async_api import async_playwright, Page, Browser


@dataclass
class FocusElement:
    """Information about a focused element in the tab order."""

    index: int
    tag: str
    id: str
    classes: list[str]
    text: str
    role: str
    tabindex: str
    aria_label: str
    href: str
    type_attr: str
    name_attr: str
    # Visual position on page
    x: float
    y: float
    width: float
    height: float
    # Focus visibility
    has_focus_visible: bool
    outline_style: str
    # DOM position
    dom_index: int  # position in document order among focusable elements
    selector: str  # CSS selector to identify this element


@dataclass
class ScanResult:
    """Complete scan result for a page."""

    url: str
    title: str
    focus_order: list[FocusElement] = field(default_factory=list)
    total_focusable: int = 0
    screenshot_base64: str = ""
    viewport_width: int = 1280
    viewport_height: int = 720
    errors: list[str] = field(default_factory=list)


# JavaScript to extract information about the currently focused element
_EXTRACT_FOCUS_JS = """
() => {
    const el = document.activeElement;
    if (!el || el === document.body || el === document.documentElement) {
        return null;
    }

    const rect = el.getBoundingClientRect();
    const styles = window.getComputedStyle(el);
    const focusStyles = window.getComputedStyle(el, ':focus-visible');

    // Try to build a unique CSS selector
    let selector = el.tagName.toLowerCase();
    if (el.id) {
        selector += '#' + el.id;
    } else if (el.className && typeof el.className === 'string') {
        selector += '.' + el.className.trim().split(/\\s+/).join('.');
    }

    // Visible text
    let text = '';
    if (el.textContent) {
        text = el.textContent.trim().substring(0, 100);
    }
    if (!text && el.value) {
        text = el.value.substring(0, 100);
    }
    if (!text && el.placeholder) {
        text = '[placeholder: ' + el.placeholder + ']';
    }

    // Check outline/focus-visible
    const outlineStyle = styles.outlineStyle;
    const outlineWidth = parseFloat(styles.outlineWidth) || 0;
    const hasFocusVisible = outlineStyle !== 'none' && outlineWidth > 0;

    return {
        tag: el.tagName.toLowerCase(),
        id: el.id || '',
        classes: el.className && typeof el.className === 'string'
            ? el.className.trim().split(/\\s+/).filter(c => c)
            : [],
        text: text,
        role: el.getAttribute('role') || '',
        tabindex: el.getAttribute('tabindex') || '',
        ariaLabel: el.getAttribute('aria-label') || '',
        href: el.getAttribute('href') || '',
        typeAttr: el.getAttribute('type') || '',
        nameAttr: el.getAttribute('name') || '',
        x: rect.x,
        y: rect.y,
        width: rect.width,
        height: rect.height,
        hasFocusVisible: hasFocusVisible,
        outlineStyle: outlineStyle + (outlineWidth > 0 ? ' ' + outlineWidth + 'px' : ''),
        selector: selector
    };
}
"""

# JavaScript to count all focusable elements in DOM order
_COUNT_FOCUSABLE_JS = """
() => {
    const focusable = document.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), ' +
        'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]), ' +
        '[contenteditable="true"]'
    );
    return focusable.length;
}
"""

# JavaScript to get DOM index of current focused element among focusable elements
_DOM_INDEX_JS = """
() => {
    const el = document.activeElement;
    if (!el || el === document.body) return -1;

    const focusable = document.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), ' +
        'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]), ' +
        '[contenteditable="true"]'
    );
    for (let i = 0; i < focusable.length; i++) {
        if (focusable[i] === el) return i;
    }
    return -1;
}
"""


class TabScanner:
    """Scans a page by pressing Tab and recording focus flow."""

    def __init__(
        self,
        max_tabs: int = 200,
        viewport_width: int = 1280,
        viewport_height: int = 720,
        wait_after_load: float = 2.0,
        headless: bool = True,
    ) -> None:
        self.max_tabs = max_tabs
        self.viewport_width = viewport_width
        self.viewport_height = viewport_height
        self.wait_after_load = wait_after_load
        self.headless = headless

    async def scan(self, url: str) -> ScanResult:
        """Scan a URL and return the focus flow."""
        result = ScanResult(
            url=url,
            title="",
            viewport_width=self.viewport_width,
            viewport_height=self.viewport_height,
        )

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                viewport={
                    "width": self.viewport_width,
                    "height": self.viewport_height,
                }
            )
            page = await context.new_page()

            try:
                await page.goto(url, wait_until="networkidle", timeout=30000)
                await page.wait_for_timeout(int(self.wait_after_load * 1000))

                result.title = await page.title()

                # Count total focusable elements
                result.total_focusable = await page.evaluate(_COUNT_FOCUSABLE_JS)

                # Take screenshot
                screenshot_bytes = await page.screenshot(type="png")
                import base64
                result.screenshot_base64 = base64.b64encode(screenshot_bytes).decode()

                # Press Tab repeatedly and record focus
                seen_selectors: list[str] = []
                consecutive_body = 0

                for i in range(self.max_tabs):
                    await page.keyboard.press("Tab")
                    await page.wait_for_timeout(100)  # Brief wait for focus to settle

                    focus_data = await page.evaluate(_EXTRACT_FOCUS_JS)

                    if focus_data is None:
                        consecutive_body += 1
                        if consecutive_body > 3:
                            # Focus is stuck on body, we've completed the cycle
                            break
                        continue

                    consecutive_body = 0

                    # Check if we've cycled back to the first element
                    selector = focus_data["selector"]
                    if seen_selectors and selector == seen_selectors[0] and i > 2:
                        break

                    # Get DOM order index
                    dom_index = await page.evaluate(_DOM_INDEX_JS)

                    element = FocusElement(
                        index=len(result.focus_order),
                        tag=focus_data["tag"],
                        id=focus_data["id"],
                        classes=focus_data["classes"],
                        text=focus_data["text"],
                        role=focus_data["role"],
                        tabindex=focus_data["tabindex"],
                        aria_label=focus_data["ariaLabel"],
                        href=focus_data["href"],
                        type_attr=focus_data["typeAttr"],
                        name_attr=focus_data["nameAttr"],
                        x=focus_data["x"],
                        y=focus_data["y"],
                        width=focus_data["width"],
                        height=focus_data["height"],
                        has_focus_visible=focus_data["hasFocusVisible"],
                        outline_style=focus_data["outlineStyle"],
                        dom_index=dom_index,
                        selector=selector,
                    )

                    result.focus_order.append(element)
                    seen_selectors.append(selector)

            except Exception as e:
                result.errors.append(str(e))
            finally:
                await browser.close()

        return result


async def scan_url(url: str, **kwargs) -> ScanResult:
    """Convenience function to scan a single URL."""
    scanner = TabScanner(**kwargs)
    return await scanner.scan(url)
