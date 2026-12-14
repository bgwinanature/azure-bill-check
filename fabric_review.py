"""Read-only seven-day reviews from a Fabric lakehouse or a local Files directory."""
from __future__ import annotations

import csv
import html
from datetime import date
from pathlib import Path

from bill_check import DAY, DailyUsage, Incomplete, Window, day, resource_key, resource_rows, show

DEFAULT_FILES = Path("/lakehouse/default/Files")
MAX_CHANGES = 1000


def read_changes(path: Path):
    """The output identifies a resource by its 1-based record number only."""
    changes = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        if next(rows, []) != ["ResourceId", "ChangeDate"]:
            raise Incomplete("The changes file needs the exact header ResourceId,ChangeDate.")
        for row in rows:
            if len(row) != 2 or len(changes) >= MAX_CHANGES:
                raise Incomplete("Use 1 to 1,000 records of two fields with no blank rows.")
            key = resource_key(row[0])
            if key in changes:
                raise Incomplete("Use each resource ID once in the changes file.")
            changes[key] = day(row[1].strip())
    if not changes:
        raise Incomplete("Include at least one resource in the changes file.")
    return changes


def review_rows(changes, rows, exclude_allocations=False):
    """A malformed export stops the batch. A gap or bad amount holds only its resource."""
    usage = {key: DailyUsage(Window.create(when, 7), exclude_allocations)
             for key, when in changes.items()}
    blocked = {}
    for key, row in rows:
        if key in blocked:
            continue
        try:
            usage[key].add(row)
        except Incomplete as exc:
            blocked[key] = str(exc)

    out = []
    for item, (key, group) in enumerate(usage.items(), 1):
        report = dict(item=item, change=group.window.change.isoformat(), status="Hold",
                      currency=None, before=None, after=None, difference=None,
                      rows=None, negative=None, marked=None, unclassified=None,
                      skipped=None, reason=blocked.get(key))
        if key not in blocked:
            try:
                result = group.finish()
            except Incomplete as exc:
                report["reason"] = str(exc)
            else:
                report.update(status="Compare", currency=result.currency,
                              before=result.before, after=result.after, difference=result.delta,
                              rows=result.included, negative=result.negative, marked=result.allocation_rows,
                              unclassified=result.unclassified_rows, skipped=result.excluded)
        out.append(report)
    return out


def below_files(root: Path, relative: str):
    # Only the supplied files. Never glob a billing folder or follow a path
    # outside Files. Different monthly snapshots can overlap without matching bytes.
    if not isinstance(relative, str) or not relative or any(c in relative for c in "\\:*?[]\r\n\x00"):
        raise Incomplete("Supply relative CSV file paths under Files using forward slashes.")
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts or candidate.suffix.lower() != ".csv":
        raise Incomplete("Supply relative CSV file paths under Files using forward slashes.")
    path = (root / candidate).resolve(strict=True)
    if root not in path.parents or not path.is_file():
        raise Incomplete("Use regular CSV files under the selected Files directory.")
    return path


def lakehouse(changes_file: str, parts, *, files_root=DEFAULT_FILES, exclude_allocations=False):
    """Do not expose file names or input rows through the public error message."""
    if type(exclude_allocations) is not bool:
        raise Incomplete("Choose True or False for excluding allocations.")
    if not isinstance(parts, (tuple, list)) or not parts:
        raise Incomplete("List each part once, for example ['costs/part1.csv'].")
    try:
        root = Path(files_root).resolve(strict=True)
        changes = read_changes(below_files(root, changes_file))
        inputs = [below_files(root, part) for part in parts]
        rows = resource_rows(inputs, set(changes), require_rule=exclude_allocations)
        return review_rows(changes, rows, exclude_allocations)
    except (OSError, RuntimeError, UnicodeError, csv.Error):
        raise Incomplete("Check the default lakehouse, permissions, paths and UTF-8 CSV format.") from None


def exercise(exclude_allocations=False):
    """Three fictional changes. No filesystem or lakehouse access."""
    changes = {"resize": date(2026, 6, 8), "missing": date(2026, 6, 8),
               "recorded-zero": date(2026, 6, 9)}

    def rows():
        for key, change in changes.items():
            for offset in range(-7, 8):
                if key == "missing" and offset == 4:
                    continue
                d = change + DAY * offset
                cost = "12" if offset < 0 else "9.50" if not offset else "5"
                currency = "GBP" if key == "recorded-zero" else "USD"
                if key == "recorded-zero" and offset > 0:
                    cost = "0"
                fields = (str(d) + "T00:00Z", str(d + DAY) + "T00:00Z", "Usage", "", currency)
                yield key, fields + (cost, False)
                if key == "resize" and offset == 2:
                    yield key, fields + ("-1.25", True)
                    yield key, fields + ("1.25", True)

    return review_rows(changes, rows(), exclude_allocations)


def table(reviews, fictional, exclude_allocations):
    """Render safe aggregates, preserving each currency and the original precision."""
    scope = "Fictional exercise" if fictional else "Selected export"
    basis = "excluding marked allocations" if exclude_allocations else "including marked allocations"
    ready = sum(r["status"] == "Compare" for r in reviews)
    totals = f"{ready} to compare · {len(reviews) - ready} on hold"
    lines = [
        '<div role="region" tabindex="0" aria-label="Azure usage comparison" '
        'style="max-width:100%;overflow:auto;font:14px/1.5 system-ui,sans-serif">',
        '<table style="width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums">',
        f'<caption style="text-align:left;padding:10px 0"><b>{scope} · {totals}</b><br>'
        f'Signed usage, {basis}. Seven UTC days on each side, excluding the change.</caption>',
        '<thead><tr style="background:#17483e;color:#ffffff">',
    ]
    for label in ("Item", "Change", "Status", "Currency", "Before", "After", "Difference", "Rows"):
        align = "center" if label == "Item" else "right"
        lines.append(f'<th scope="col" style="padding:8px;text-align:{align}">{label}</th>')
    lines.append("</tr></thead><tbody>")
    for row in reviews:
        lines.append(f'<tr><th scope="row">{row["item"]}</th>')
        for field in ("change", "status", "currency", "before", "after", "difference", "rows"):
            value = row[field]
            if value is None:
                text = "—"
            elif field in ("before", "after", "difference"):
                text = show(value)
            else:
                text = str(value)
            lines.append('<td style="text-align:right;padding:8px;white-space:nowrap">' +
                         html.escape(text) + '</td>')
        reason = row["reason"] or (
            f'{row["negative"]} negative included · {row["marked"]} allocation rows found · '
            f'{row["unclassified"]} with unknown allocation status · '
            f'{row["skipped"]} corrections or non-usage rows skipped across all dates'
        )
        lines.append('</tr><tr><td colspan="8" style="text-align:left;border-bottom:1px solid #9aa;'
                     f'padding:0 10px 12px">{html.escape(reason)}</td></tr>')
    lines.append("</tbody></table></div>")
    return "\n".join(lines)
