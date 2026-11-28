"""Картинка с итогами года."""

from __future__ import annotations

from decimal import Decimal

from .. import timeutil
from ..formatting import money, money_short, with_plural
from ..models import YearReport
from ..reporting import year_delta_text
from . import blocks, monthly, svg, theme
from .text import FontBook

ZERO = Decimal(0)
CHART_H = 204


def render_year(
    report: YearReport,
    fonts: FontBook,
    *,
    tz_name: str = "Europe/Moscow",
    currency: str = "₽",
) -> str:
    defs: list[str] = [monthly._glow_def()]
    body: list[str] = []
    width = theme.WIDTH

    y = _header(body, report, fonts, currency)
    if report.people and any(val > 0 for _, val in report.monthly_totals):
        y = monthly._section(body, fonts, y, "ПО МЕСЯЦАМ")
        y = _year_chart(body, report, fonts, y, currency)

    y = blocks.category_strip(body, report.by_category, fonts, y, currency) + 28

    if report.people:
        y = monthly._section(
            body, fonts, y, "КТО СКОЛЬКО ПОТРАТИЛ ЗА ГОД", "▲ выше в топе — значит потратил больше"
        )
        y = monthly._leaderboard(
            body, defs, report.people, fonts, y, currency, period_km_label="за год"
        )
    else:
        y = monthly._empty_state(
            body, fonts, y, title=f"За {report.year} год никто ничего не потратил"
        )

    if report.top_expenses:
        y = monthly._section(body, fonts, y, "САМОЕ ДОРОГОЕ ЗА ГОД")
        y = monthly._top_expenses(body, report.top_expenses, fonts, y, tz_name, currency)

    if report.fun_fact:
        y = monthly._footer(body, report.fun_fact, fonts, y)

    height = y + theme.PAD
    background = (
        svg.rect(0, 0, width, height, fill=theme.BG)
        + svg.rect(0, 0, width, min(height, 420), fill="url(#glow)")
    )
    return svg.document(width, height, "".join(defs), background + "".join(body))


def _header(body: list[str], report: YearReport, fonts: FontBook, currency: str) -> float:
    right = theme.WIDTH - theme.PAD

    body.append(
        svg.text(
            theme.PAD, 64, "АВТОБУХГАЛТЕРИЯ",
            size=15, weight=700, fill=theme.MUTED, tracking=5.5,
        )
    )
    body.append(
        svg.text(
            theme.PAD, 126, f"ИТОГИ {report.year}",
            size=52, weight=900, fill=theme.TEXT, tracking=-1,
        )
    )

    people_count = len(report.people)
    expense_count = sum(person.count for person in report.people)
    subtitle = (
        f"{with_plural(people_count, 'участник', 'участника', 'участников')} · "
        f"{with_plural(expense_count, 'трата', 'траты', 'трат')}"
    )
    if report.total_km:
        subtitle += f" · {report.total_km:,} км".replace(",", " ")
    body.append(svg.text(theme.PAD, 162, subtitle, size=17, weight=400, fill=theme.MUTED))

    body.append(
        svg.text(
            right, 122, money(report.total, currency),
            size=44, weight=900, fill=theme.GOLD, anchor="end", tracking=-0.5,
        )
    )
    delta = year_delta_text(report.total, report.prev_total, report.year - 1)
    if delta:
        color = theme.DOWN if report.total > report.prev_total else theme.UP
        if delta.startswith("как"):
            color = theme.MUTED
        body.append(
            svg.text(right, 156, delta, size=17, weight=600, fill=color, anchor="end")
        )

    return monthly.HEADER_H


def _year_chart(
    body: list[str], report: YearReport, fonts: FontBook, y: float, currency: str
) -> float:
    width = theme.WIDTH - theme.PAD * 2
    body.append(svg.rect(theme.PAD, y, width, CHART_H, rx=22, fill=theme.CARD))

    months = report.monthly_totals or [(m, ZERO) for m in range(1, 13)]
    columns = len(months)
    gap = 12
    pad_x = 32
    inner = width - pad_x * 2
    column_w = (inner - gap * (columns - 1)) / columns
    baseline = y + CHART_H - 42
    max_value = max((value for _, value in months), default=ZERO) or Decimal(1)

    for position, (month_num, value) in enumerate(months):
        x = theme.PAD + pad_x + position * (column_w + gap)
        is_peak = value > 0 and value == max_value
        bar_h = float(Decimal(110) * (value / max_value)) if max_value else 0
        bar_h = max(bar_h, 6 if value > 0 else 3)
        color = theme.GOLD if is_peak else theme.CHART_BAR

        body.append(svg.rect(x, baseline - bar_h, column_w, bar_h, rx=8, fill=color))
        if value > 0:
            label = money_short(value, "").strip()
            body.append(
                svg.text(
                    x + column_w / 2, baseline - bar_h - 10, label,
                    size=12, weight=700,
                    fill=theme.TEXT if is_peak else theme.MUTED, anchor="middle",
                )
            )
        body.append(
            svg.text(
                x + column_w / 2, baseline + 24,
                timeutil.MONTHS_NOMINATIVE[month_num - 1][:3],
                size=13, weight=600,
                fill=theme.TEXT if is_peak else theme.DIM, anchor="middle",
            )
        )

    return y + CHART_H + 24
