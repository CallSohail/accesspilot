"""Report serializers.

- ``to_json``: the canonical, machine-readable report.
- ``to_html``: a self-contained, human-readable HTML report (no external
  assets) so it can be downloaded and shared safely.

Both are generated from the already-validated ``Report`` model; we do no
extra analysis here.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from .models import Finding, FindingSource, Report, Severity
from .report_template import REPORT_CSS, REPORT_PAGE_TEMPLATE

_SEVERITY_ORDER = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def to_json(report: Report) -> str:
    return json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False)


def _sev_class(sev: Severity) -> str:
    return {"error": "sev-error", "warning": "sev-warning", "info": "sev-info"}[sev.value]


def _src_badge(src: FindingSource) -> str:
    labels = {
        FindingSource.DETERMINISTIC: "deterministic",
        FindingSource.AI: "AI suggestion",
        FindingSource.HUMAN: "needs human review",
    }
    return f'<span class="badge badge-{src.value}">{labels[src]}</span>'


def to_html(report: Report) -> str:
    findings = sorted(
        report.findings, key=lambda f: (_sev_class_rank(f.severity), f.location)
    )
    rows = []
    for f in findings:
        wcag = f'<code class="wcag">{escape(f.wcag_ref)}</code>' if f.wcag_ref else ""
        detail = (
            f'<p class="detail"><strong>Detail:</strong> {escape(f.detail)}</p>'
            if f.detail
            else ""
        )
        sug = (
            f'<div class="suggestion"><strong>Suggested:</strong> '
            f'<pre>{escape(f.suggestion)}</pre></div>'
            if f.suggestion
            else ""
        )
        rows.append(
            f"""
    <li class="finding {_sev_class(f.severity)}">
      <div class="finding-head">
        <span class="sev">{f.severity.value.upper()}</span>
        {_src_badge(f.source)}
        {wcag}
        <span class="loc">{escape(f.location)}</span>
      </div>
      <p class="desc">{escape(f.description)}</p>
      {detail}
      <p class="remediation"><strong>How to fix:</strong> {escape(f.remediation)}</p>
      {sug}
    </li>"""
        )

    suggestions = []
    for s in report.suggestions:
        suggestions.append(
            f"""
    <li class="sugg">
      <div class="sugg-loc">{escape(s.location)} <span class="badge badge-{s.source.value}">{s.source.value}</span></div>
      <div class="diff">
        <div class="diff-before"><div class="diff-label">Before</div><pre>{escape(s.before)}</pre></div>
        <div class="diff-after"><div class="diff-label">After</div><pre>{escape(s.after)}</pre></div>
      </div>
      <p class="sugg-why">{escape(s.rationale)}</p>
    </li>"""
        )

    notes = "".join(
        f"<li>{escape(n)}</li>" for n in report.notes
    ) or "<li>No notes.</li>"
    ai_line = (
        f"AI suggestions available (model: {escape(report.ai_model or 'n/a')})."
        if report.ai_available
        else "AI suggestions are not enabled for this run (no provider configured)."
    )

    return REPORT_PAGE_TEMPLATE.substitute(
        css=REPORT_CSS,
        filename=escape(report.document.filename),
        kind=report.document.kind.value,
        num_blocks=report.document.num_blocks,
        created_at=escape(report.created_at.isoformat()),
        errors=report.summary.errors,
        warnings=report.summary.warnings,
        info=report.summary.info,
        ai_line=ai_line,
        findings_count=len(findings),
        findings_rows="".join(rows)
        or '<li class="finding sev-info">No findings detected.</li>',
        suggestions_count=len(report.suggestions),
        suggestions_rows="".join(suggestions)
        or '<li class="sugg">No before/after suggestions generated.</li>',
        notes=notes,
    )


def _sev_class_rank(sev: Severity) -> int:
    return _SEVERITY_ORDER[sev]
