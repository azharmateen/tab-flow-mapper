"""Click CLI for tab-flow-mapper."""

from __future__ import annotations

import asyncio
import os

import click
from rich.console import Console

from .analyzer import FocusAnalyzer
from .reporter import Reporter
from .scanner import TabScanner

console = Console()


@click.group()
@click.version_option(version="0.1.0")
def cli() -> None:
    """tab-flow-mapper: Map keyboard focus order and find accessibility traps."""
    pass


@cli.command()
@click.argument("url")
@click.option("--output", "-o", default="reports", help="Output directory (default: reports)")
@click.option("--format", "-f", "fmt",
              type=click.Choice(["terminal", "json", "html", "sarif", "all"]),
              default="terminal", help="Report format")
@click.option("--max-tabs", default=200, help="Maximum Tab presses (default: 200)")
@click.option("--width", default=1280, help="Viewport width (default: 1280)")
@click.option("--height", default=720, help="Viewport height (default: 720)")
@click.option("--wait", default=2.0, help="Seconds to wait after page load (default: 2.0)")
@click.option("--headed", is_flag=True, help="Run browser in headed mode (visible)")
def scan(
    url: str,
    output: str,
    fmt: str,
    max_tabs: int,
    width: int,
    height: int,
    wait: float,
    headed: bool,
) -> None:
    """Scan a URL and map its keyboard focus order.

    Examples:
        tab-flow-mapper scan http://localhost:3000
        tab-flow-mapper scan https://example.com --format all
        tab-flow-mapper scan http://localhost:3000 --format html -o ./a11y-reports
    """
    console.print(f"[bold]Scanning: {url}[/bold]")

    scanner = TabScanner(
        max_tabs=max_tabs,
        viewport_width=width,
        viewport_height=height,
        wait_after_load=wait,
        headless=not headed,
    )

    with console.status("[bold green]Running headless browser scan..."):
        scan_result = asyncio.run(scanner.scan(url))

    if scan_result.errors:
        for error in scan_result.errors:
            console.print(f"[red]Error: {error}[/red]")

    console.print(
        f"  Found [cyan]{scan_result.total_focusable}[/cyan] focusable elements, "
        f"reached [cyan]{len(scan_result.focus_order)}[/cyan] via Tab"
    )

    # Analyze
    analyzer = FocusAnalyzer()
    analysis = analyzer.analyze(scan_result)

    # Report
    reporter = Reporter(analysis, screenshot_b64=scan_result.screenshot_base64)

    if fmt in ("terminal", "all"):
        reporter.terminal()

    if fmt in ("json", "all"):
        path = reporter.to_json(os.path.join(output, "focus-flow.json"))
        console.print(f"  JSON:  [cyan]{path}[/cyan]")

    if fmt in ("html", "all"):
        path = reporter.to_html(os.path.join(output, "focus-flow.html"))
        console.print(f"  HTML:  [cyan]{path}[/cyan]")

    if fmt in ("sarif", "all"):
        path = reporter.to_sarif(os.path.join(output, "focus-flow.sarif"))
        console.print(f"  SARIF: [cyan]{path}[/cyan]")

    # Exit code for CI
    if not analysis.passed:
        console.print(
            f"\n[red]FAIL: {analysis.errors} error(s), "
            f"{analysis.warnings} warning(s)[/red]"
        )
        raise SystemExit(1)
    else:
        console.print(f"\n[green]PASS: Score {analysis.score}/100[/green]")


@cli.command()
@click.argument("url")
@click.option("--output", "-o", default="reports", help="Output directory")
def report(url: str, output: str) -> None:
    """Generate a full HTML report for a URL.

    Shortcut for: scan URL --format all
    """
    ctx = click.get_current_context()
    ctx.invoke(
        scan,
        url=url,
        output=output,
        fmt="all",
        max_tabs=200,
        width=1280,
        height=720,
        wait=2.0,
        headed=False,
    )


@cli.command()
@click.argument("url")
@click.option("--strict", is_flag=True, help="Fail on warnings too (not just errors)")
@click.option("--max-tabs", default=200, help="Maximum Tab presses")
def audit(url: str, strict: bool, max_tabs: int) -> None:
    """Audit a URL for keyboard accessibility issues (CI-friendly).

    Returns exit code 1 on failure (errors found).
    With --strict, also fails on warnings.

    Example:
        tab-flow-mapper audit http://localhost:3000 --strict
    """
    scanner = TabScanner(max_tabs=max_tabs, headless=True)

    with console.status("[bold green]Auditing..."):
        scan_result = asyncio.run(scanner.scan(url))

    analyzer = FocusAnalyzer()
    analysis = analyzer.analyze(scan_result)

    reporter = Reporter(analysis)
    reporter.terminal()

    failed = analysis.errors > 0 or (strict and analysis.warnings > 0)

    if failed:
        msg = f"{analysis.errors} error(s)"
        if strict:
            msg += f", {analysis.warnings} warning(s)"
        console.print(f"\n[red]AUDIT FAILED: {msg}[/red]")
        raise SystemExit(1)
    else:
        console.print(f"\n[green]AUDIT PASSED: Score {analysis.score}/100[/green]")


if __name__ == "__main__":
    cli()
