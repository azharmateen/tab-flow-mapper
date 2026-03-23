"""Generate interactive HTML visualization of focus flow."""

from __future__ import annotations

import os
from xml.sax.saxutils import escape

from .analyzer import AnalysisResult
from .scanner import FocusElement


def generate_html_visualization(
    analysis: AnalysisResult,
    screenshot_base64: str = "",
    output_path: str = "focus-flow.html",
) -> str:
    """Generate an interactive HTML page showing tab order as arrows on screenshot."""

    # Build element markers and arrows
    markers_html = ""
    arrows_js = ""
    details_html = ""

    for i, elem in enumerate(analysis.focus_order):
        # Number badge at element position
        color = "#3fb950" if elem.has_focus_visible else "#f85149"
        label = elem.text[:25] or elem.id or elem.tag
        escaped_label = escape(label).replace("'", "\\'")

        markers_html += f"""
        <div class="focus-marker" id="marker-{i}"
             style="left:{elem.x}px;top:{elem.y}px;width:{max(elem.width, 24)}px;height:{max(elem.height, 24)}px;"
             data-index="{i}" onclick="highlight({i})">
            <span class="marker-badge" style="background:{color}">{i + 1}</span>
        </div>"""

        # Arrow from previous to current
        if i > 0:
            prev = analysis.focus_order[i - 1]
            arrows_js += f"""
            drawArrow({prev.x + prev.width / 2}, {prev.y + prev.height / 2},
                      {elem.x + elem.width / 2}, {elem.y + elem.height / 2}, ctx, {i});"""

        # Details panel entry
        vis_icon = "pass" if elem.has_focus_visible else "fail"
        details_html += f"""
        <div class="detail-row" id="detail-{i}" onclick="highlight({i})">
            <span class="detail-num" style="background:{color}">{i + 1}</span>
            <span class="detail-tag">&lt;{escape(elem.tag)}&gt;</span>
            <span class="detail-label">{escape(label)}</span>
            <span class="detail-vis {vis_icon}">{vis_icon.upper()}</span>
        </div>"""

    # Violations summary
    violations_html = ""
    for v in analysis.violations:
        sev_class = v.severity.value
        violations_html += f"""
        <div class="violation {sev_class}">
            <span class="sev-badge">{v.severity.value.upper()}</span>
            <span class="rule-id">{escape(v.rule_id)}: {escape(v.rule_name)}</span>
            <p>{escape(v.message)}</p>
        </div>"""

    bg_image = ""
    if screenshot_base64:
        bg_image = f"background-image: url('data:image/png;base64,{screenshot_base64}');"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Focus Flow: {escape(analysis.title or analysis.url)}</title>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
       background:#0d1117; color:#c9d1d9; }}
.header {{ padding:16px 24px; background:#161b22; border-bottom:1px solid #30363d;
           display:flex; justify-content:space-between; align-items:center; }}
.header h1 {{ font-size:1.2rem; color:#58a6ff; }}
.score {{ font-size:2rem; font-weight:700; }}
.score.pass {{ color:#3fb950; }}
.score.fail {{ color:#f85149; }}
.main {{ display:flex; height:calc(100vh - 60px); }}
.viewport {{ flex:1; position:relative; overflow:auto; }}
.viewport-inner {{ position:relative; width:{analysis.focus_order[-1].x + 200 if analysis.focus_order else 1280}px;
                   height:{max(e.y + e.height + 100 for e in analysis.focus_order) if analysis.focus_order else 720}px;
                   {bg_image} background-size:cover; background-repeat:no-repeat; }}
canvas {{ position:absolute; top:0; left:0; pointer-events:none; }}
.focus-marker {{ position:absolute; border:2px solid rgba(88,166,255,0.5);
                border-radius:4px; cursor:pointer; transition:border-color 0.2s; }}
.focus-marker:hover,.focus-marker.active {{ border-color:#58a6ff; background:rgba(88,166,255,0.1); }}
.marker-badge {{ position:absolute; top:-12px; left:-8px; width:22px; height:22px;
                border-radius:50%; color:white; font-size:11px; font-weight:700;
                display:flex; align-items:center; justify-content:center; z-index:10; }}
.sidebar {{ width:380px; overflow-y:auto; border-left:1px solid #30363d; background:#161b22; }}
.sidebar h2 {{ padding:12px 16px; font-size:0.85rem; color:#8b949e;
              text-transform:uppercase; letter-spacing:0.05em; border-bottom:1px solid #30363d; }}
.stats {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; padding:12px 16px; }}
.stat {{ background:#0d1117; border-radius:6px; padding:8px 12px; }}
.stat-label {{ font-size:0.75rem; color:#8b949e; }}
.stat-value {{ font-size:1.1rem; font-weight:600; }}
.detail-row {{ display:flex; align-items:center; gap:8px; padding:6px 16px;
              border-bottom:1px solid #21262d; cursor:pointer; font-size:0.85rem; }}
.detail-row:hover,.detail-row.active {{ background:#0d1117; }}
.detail-num {{ width:24px; height:24px; border-radius:50%; color:white; font-size:11px;
              font-weight:700; display:flex; align-items:center; justify-content:center; flex-shrink:0; }}
.detail-tag {{ color:#8b949e; flex-shrink:0; }}
.detail-label {{ flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.detail-vis {{ font-size:0.7rem; font-weight:700; padding:2px 6px; border-radius:3px; }}
.detail-vis.pass {{ background:#238636; color:white; }}
.detail-vis.fail {{ background:#da3633; color:white; }}
.violation {{ padding:10px 16px; border-bottom:1px solid #21262d; }}
.violation p {{ font-size:0.8rem; color:#8b949e; margin-top:4px; }}
.sev-badge {{ font-size:0.7rem; font-weight:700; padding:2px 8px; border-radius:3px; margin-right:6px; }}
.error .sev-badge {{ background:#da3633; color:white; }}
.warning .sev-badge {{ background:#9e6a03; color:white; }}
.info .sev-badge {{ background:#1f6feb; color:white; }}
.rule-id {{ font-weight:600; font-size:0.85rem; }}
</style>
</head>
<body>
<div class="header">
    <div>
        <h1>Focus Flow Map</h1>
        <span style="font-size:0.85rem;color:#8b949e;">{escape(analysis.url)}</span>
    </div>
    <div class="score {'pass' if analysis.passed else 'fail'}">{analysis.score}/100</div>
</div>
<div class="main">
    <div class="viewport">
        <div class="viewport-inner" id="viewport-inner">
            <canvas id="arrows"></canvas>
            {markers_html}
        </div>
    </div>
    <div class="sidebar">
        <h2>Summary</h2>
        <div class="stats">
            <div class="stat">
                <div class="stat-label">Focusable</div>
                <div class="stat-value">{analysis.total_focusable}</div>
            </div>
            <div class="stat">
                <div class="stat-label">Reached</div>
                <div class="stat-value">{analysis.total_reached}</div>
            </div>
            <div class="stat">
                <div class="stat-label">Coverage</div>
                <div class="stat-value">{analysis.coverage_pct:.0f}%</div>
            </div>
            <div class="stat">
                <div class="stat-label">Focus Visible</div>
                <div class="stat-value">{analysis.focus_visible_pct:.0f}%</div>
            </div>
        </div>

        <h2>Violations ({len(analysis.violations)})</h2>
        {violations_html if violations_html else '<p style="padding:12px 16px;color:#3fb950;">No violations found!</p>'}

        <h2>Tab Order ({len(analysis.focus_order)} elements)</h2>
        {details_html}
    </div>
</div>
<script>
const canvas = document.getElementById('arrows');
const container = document.getElementById('viewport-inner');
canvas.width = container.scrollWidth;
canvas.height = container.scrollHeight;
const ctx = canvas.getContext('2d');

function drawArrow(x1, y1, x2, y2, ctx, idx) {{
    const dx = x2 - x1, dy = y2 - y1;
    const angle = Math.atan2(dy, dx);
    const len = Math.sqrt(dx*dx + dy*dy);
    if (len < 5) return;

    ctx.beginPath();
    ctx.strokeStyle = 'rgba(88,166,255,0.3)';
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 4]);
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
    ctx.setLineDash([]);

    // Arrowhead
    const headLen = 8;
    ctx.beginPath();
    ctx.fillStyle = 'rgba(88,166,255,0.5)';
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle - 0.4), y2 - headLen * Math.sin(angle - 0.4));
    ctx.lineTo(x2 - headLen * Math.cos(angle + 0.4), y2 - headLen * Math.sin(angle + 0.4));
    ctx.closePath();
    ctx.fill();
}}

{arrows_js}

function highlight(idx) {{
    document.querySelectorAll('.focus-marker,.detail-row').forEach(el => el.classList.remove('active'));
    const marker = document.getElementById('marker-' + idx);
    const detail = document.getElementById('detail-' + idx);
    if (marker) {{ marker.classList.add('active'); marker.scrollIntoView({{behavior:'smooth',block:'center'}}); }}
    if (detail) {{ detail.classList.add('active'); detail.scrollIntoView({{behavior:'smooth',block:'center'}}); }}
}}
</script>
</body>
</html>"""

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w") as f:
        f.write(html)

    return output_path
