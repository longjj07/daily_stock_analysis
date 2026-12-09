# -*- coding: utf-8 -*-
"""Feishu Card JSON 2.0 (``schema: "2.0"``) builder for structured reports.

Draws from proven Feishu Card 2.0 patterns (``header.subtitle`` +
``text_tag_list``, ``column_set`` 2x2 sniper & KPI grids, Unicode attribution
bars, and native ``collapsible_panel`` for secondary details so 100% of report
information stays accessible even when no public ``DSA_WEB_URL`` is configured).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from zoneinfo import ZoneInfo

    _BEIJING_TZ: Any = ZoneInfo("Asia/Shanghai")
except Exception:  # pragma: no cover - tzdata missing on some hosts
    _BEIJING_TZ = timezone(timedelta(hours=8))

from src.formatters import FENCED_CODE_BLOCK_RE, extract_market_review_summary_lines

_DATE_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?")


def _beijing_hour_label() -> str:
    """Hour-precision Beijing timestamp used in card and fold titles."""
    return datetime.now(_BEIJING_TZ).strftime("%Y-%m-%d %H:00")


def _stamp_title(title: str) -> str:
    """Stamp a card title with the Beijing hour, mirroring the Markdown card path."""
    label = _beijing_hour_label()
    text = str(title or "").strip()
    if label in text:
        return text
    match = _DATE_TS_RE.search(text)
    if match:
        # Only rewrite a stamp for today; a historical report date stays as it is.
        if match.group(0)[:10] != label[:10]:
            return text
        return text[:match.start()] + label + text[match.end():]
    return f"{text} · {label}" if text else label


def _panel_stamp(report_date: Any) -> str:
    """Fold-title timestamp: Beijing hour for today, the report date otherwise."""
    label = _beijing_hour_label()
    match = _DATE_TS_RE.search(str(report_date or ""))
    if not match:
        return label
    stamp = match.group(0)
    if stamp[:10] == label[:10]:
        return label
    return stamp


def _strip_date_prefix(text: str) -> str:
    return re.sub(r"^\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\s*", "", text).strip()

_ACTION_HEADER_TEMPLATE = {
    "buy": "green",
    "sell": "red",
    "alert": "red",
    "hold": "orange",
}

_ACTION_TAG_COLOR = {
    "buy": "green",
    "sell": "red",
    "alert": "red",
    "hold": "orange",
}

_SNIPER_FONT_COLOR = {
    "buy": "green",
    "secondary": "blue",
    "stop": "red",
    "target": "orange",
}

# Real Feishu desktop/mobile clients render saturated column background_style values
# ("red", "green", "blue", "orange", etc.) as heavy dark solid blocks that swallow
# semantic <font color='...'> text. Restrict column backgrounds to neutral surfaces.
_SAFE_COLUMN_BACKGROUNDS = frozenset({"grey", "default"})

_FEISHU_CTRL_TAG_RE = re.compile(r"</?(?:at|font|text_tag|a)\b[^>]*>", re.IGNORECASE)
_FEISHU_FALLBACK_STRIP_RE = re.compile(r"</?(?:font|text_tag)\b[^>]*>", re.IGNORECASE)


def _esc_md(val: object) -> str:
    """Escape untrusted free text for Feishu Card 2.0 ``markdown`` elements.

    Prevents ``*ST`` stock names from breaking bold syntax, backticks from
    breaking inline code spans, and ``<at id=all>`` from triggering mentions.
    """
    text = str(val or "")
    text = _FEISHU_CTRL_TAG_RE.sub("", text)
    text = text.replace("<at", "&lt;at").replace("<AT", "&lt;AT")
    text = text.replace("\\", "\\\\").replace("*", r"\*").replace("`", r"\`").replace("~", r"\~")
    return text


def _unicode_bar(pct: int, width: int = 8) -> str:
    clamped = max(0, min(100, int(pct)))
    filled = round(clamped * width / 100)
    return "█" * filled + "░" * (width - filled)


def _column_set_row(cells: Sequence[Tuple[str, str]], *, background: str = "grey") -> Dict[str, Any]:
    """Build a 2-column Feishu Card 2.0 ``column_set`` row.

    ``cells`` is a sequence of ``(markdown_content, col_bg)`` pairs. Only
    neutral column surfaces (``"grey"`` / ``"default"``) are emitted so
    semantic ``<font>`` and ``<text_tag>`` colors stay crisp in Feishu clients.
    """
    columns: List[Dict[str, Any]] = []
    default_bg = background if background in _SAFE_COLUMN_BACKGROUNDS else "grey"
    for content, col_bg in cells:
        col: Dict[str, Any] = {
            "tag": "column",
            "width": "weighted",
            "weight": 1,
            "vertical_align": "top",
            "elements": [{"tag": "markdown", "content": content}],
        }
        chosen_bg = col_bg if col_bg in _SAFE_COLUMN_BACKGROUNDS else default_bg
        if chosen_bg:
            col["background_style"] = chosen_bg
            col["padding"] = "6px 8px"
        columns.append(col)
    return {
        "tag": "column_set",
        "flex_mode": "bisect",
        "horizontal_spacing": "small",
        "columns": columns,
    }


def _collapsible_panel(title: str, elements: List[Dict[str, Any]], *, expanded: bool = False) -> Dict[str, Any]:
    return {
        "tag": "collapsible_panel",
        "expanded": expanded,
        "background_color": "default",
        "header": {
            "title": {"tag": "markdown", "content": f"**{_esc_md(title)}**"},
        },
        "border": {"color": "grey", "corner_radius": "6px"},
        "elements": elements,
    }


def _ui(lang: str) -> Dict[str, str]:
    if lang == "en":
        return {
            "risk_alerts": "Risk Alerts",
            "battle_levels": "Execution Levels",
            "position": "Position & Discipline",
            "attribution": "Signal Attribution",
            "checklist": "Checklist",
            "details_panel": "View Full Details (Passed Checks · Technicals · Financials · Intel)",
            "market_details_panel": "View Session Commentary",
            "leading": "Leading ",
            "lagging": "Lagging ",
            "open_web": "Open Web Workbench",
            "score": "Score",
            "pos_prefix": "Pos",
            "bull": "Bull",
            "bear": "Bear",
            "no_pos": "No Pos",
            "has_pos": "Holding",
            "entry": "Entry",
            "risk_ctrl": "Risk Ctrl",
            "catalysts": "Catalysts",
            "financials": "Financials & Dividends",
            "boards": "Boards",
            "sources": "Sources",
            "buy_tag": "Buy",
            "hold_tag": "Watch",
            "sell_tag": "Sell",
        }
    if lang == "ko":
        return {
            "risk_alerts": "리스크 경보",
            "battle_levels": "매매 가격대",
            "position": "포지션 및 리스크 관리",
            "attribution": "신호 기여도",
            "checklist": "체크리스트",
            "details_panel": "상세 보기 (통과 항목 · 기술 지표 · 재무 · 뉴스)",
            "market_details_panel": "시황 요약 펼치기",
            "leading": "강세 ",
            "lagging": "약세 ",
            "open_web": "웹 워크벤치 열기",
            "score": "점수",
            "pos_prefix": "비중",
            "bull": "강세",
            "bear": "약세",
            "no_pos": "미보유",
            "has_pos": "보유중",
            "entry": "진입",
            "risk_ctrl": "리스크",
            "catalysts": "촉매",
            "financials": "재무 및 배당",
            "boards": "섹터",
            "sources": "출처",
            "buy_tag": "매수",
            "hold_tag": "관망",
            "sell_tag": "매도",
        }
    return {
        "risk_alerts": "风险警报",
        "battle_levels": "作战点位",
        "position": "仓位与执行纪律",
        "attribution": "信号归因",
        "checklist": "检查清单",
        "details_panel": "展开完整详情（通过项 · 行情技术 · 财务 · 情报与来源）",
        "market_details_panel": "展开完整复盘摘要",
        "leading": "领涨",
        "lagging": "领跌",
        "open_web": "打开 Web 工作台追问",
        "score": "评分",
        "pos_prefix": "仓位",
        "bull": "看多",
        "bear": "看空",
        "no_pos": "空仓",
        "has_pos": "持仓",
        "entry": "建仓",
        "risk_ctrl": "风控",
        "catalysts": "利好催化",
        "financials": "财务与股东回报",
        "boards": "关联板块",
        "sources": "数据来源",
        "buy_tag": "买",
        "hold_tag": "观",
        "sell_tag": "卖",
    }


def _target_panel(title: str, elements: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One fold per target: the header only shows the target and time."""
    return _collapsible_panel(title, elements, expanded=False)


def _stock_fold_title(s: Any, stamp: str) -> str:
    """Fold header for one stock: signal emoji, name (code), and time."""
    emoji = str(getattr(s, "signal_emoji", "") or "").strip()
    name = str(getattr(s, "name", "") or "").strip()
    code = str(getattr(s, "code", "") or "").strip()
    label = " ".join(
        part for part in (emoji, f"{name} ({code})".strip() if name else code) if part
    ).strip()
    return f"{label} · {stamp}" if stamp else label


def _build_stock_elements(
    s: Any,
    ui: Dict[str, str],
    *,
    show_stock_heading: bool = False,
    nest_details: bool = True,
) -> List[Dict[str, Any]]:
    elems: List[Dict[str, Any]] = []

    if show_stock_heading:
        score = getattr(s, "sentiment_score", None)
        score_s = f" · {ui['score']} **{score}**" if score is not None else ""
        px = _esc_md(getattr(s, "current_price", ""))
        chg = _esc_md(getattr(s, "change_pct", ""))
        px_s = f"{px} {chg}".strip()
        elems.append({
            "tag": "markdown",
            "content": (
                f"**{_esc_md(getattr(s, 'signal_emoji', ''))} {_esc_md(getattr(s, 'name', ''))} (`{_esc_md(getattr(s, 'code', ''))}`)**"
                f" — **{_esc_md(getattr(s, 'signal_text', ''))}**{score_s}"
                + (f" ({px_s})" if px_s else "")
            ),
        })

    # One-sentence core conclusion
    one = _esc_md(getattr(s, "one_sentence", ""))
    time_s = _esc_md(getattr(s, "time_sensitivity", ""))
    if one:
        content = f"**{one}**"
        if time_s:
            content += f"\n<font color='grey'>{time_s}</font>"
        elems.append({"tag": "markdown", "content": content})

    # Alert-First risk alerts
    risks = list(getattr(s, "risk_alerts", ()) or ())
    if risks:
        r_lines = [f"<font color='red'>**⚠ {ui['risk_alerts']}**</font>"]
        for r in risks:
            r_lines.append(f"• <font color='red'>{_esc_md(r)}</font>")
        elems.append({"tag": "markdown", "content": "\n".join(r_lines)})

    # 2x2 Battle Plan Sniper column_set grid (neutral grey tiles + semantic <text_tag> & <font>)
    levels = list(getattr(s, "sniper_levels", ()) or ())
    if levels:
        elems.append({"tag": "markdown", "content": f"**▸ {ui['battle_levels']}**"})
        for i in range(0, len(levels), 2):
            pair = levels[i:i + 2]
            cells: List[Tuple[str, str]] = []
            for lv in pair:
                color = _SNIPER_FONT_COLOR.get(getattr(lv, "tone", ""), "default")
                lv_label = _esc_md(lv.label)
                lv_price = _esc_md(lv.price)
                lv_note = _esc_md(getattr(lv, "note", ""))
                label_txt = (
                    f"<text_tag color='{color}'>{lv_label}</text_tag>"
                    if color != "default"
                    else f"**{lv_label}**"
                )
                price_txt = (
                    f"<font color='{color}'>**{lv_price}**</font>"
                    if color != "default"
                    else f"**{lv_price}**"
                )
                note_txt = f"\n<font color='grey'>{lv_note}</font>" if lv_note else ""
                cells.append((f"{label_txt}\n{price_txt}{note_txt}", "grey"))
            elems.append(_column_set_row(cells))

    # Position & discipline
    pos_size = _esc_md(getattr(s, "position_size", ""))
    entry_plan = _esc_md(getattr(s, "entry_plan", ""))
    risk_ctrl = _esc_md(getattr(s, "risk_control", ""))
    pos_no = _esc_md(getattr(s, "position_no", ""))
    pos_has = _esc_md(getattr(s, "position_has", ""))
    pos_lines: List[str] = []
    if pos_size:
        pos_lines.append(f"**▸ {ui['position']}**：`{pos_size}`")
    elif entry_plan or risk_ctrl or pos_no or pos_has:
        pos_lines.append(f"**▸ {ui['position']}**")
    if entry_plan:
        pos_lines.append(f"• **{ui['entry']}**：{entry_plan}")
    if risk_ctrl:
        pos_lines.append(f"• <font color='red'>**{ui['risk_ctrl']}**</font>：{risk_ctrl}")
    if pos_no:
        pos_lines.append(f"• **{ui['no_pos']}**：{pos_no}")
    if pos_has:
        pos_lines.append(f"• **{ui['has_pos']}**：{pos_has}")
    if pos_lines:
        elems.append({"tag": "markdown", "content": "\n".join(pos_lines)})

    # Checklist: risk & missing items upfront; passed items folded into collapsible_panel
    checklist = getattr(s, "checklist", None)
    passed_items: List[Any] = []
    if checklist and getattr(checklist, "items", ()):
        top_items = []
        for it in checklist.items:
            if getattr(it, "status", "") == "pass":
                passed_items.append(it)
            else:
                top_items.append(it)
        summary_s = f" · {_esc_md(checklist.summary)}" if getattr(checklist, "summary", "") else ""
        if top_items:
            c_lines = [f"**▸ {ui['checklist']}**{summary_s}"]
            for it in top_items:
                c_lines.append(f"• {_esc_md(it.icon)} {_esc_md(it.text)}")
            elems.append({"tag": "markdown", "content": "\n".join(c_lines)})
        elif passed_items:
            elems.append({"tag": "markdown", "content": f"**▸ {ui['checklist']}**{summary_s}"})

    # Signal Attribution with Unicode progress bars
    attr = getattr(s, "attribution", None)
    if attr and (getattr(attr, "weights", ()) or getattr(attr, "bull_signal", "") or getattr(attr, "bear_signal", "")):
        a_lines = [f"**▸ {ui['attribution']}**"]
        for w in getattr(attr, "weights", ()) or ():
            a_lines.append(f"`{_unicode_bar(w.pct)}` **{w.pct}%** {_esc_md(w.label)}")
        if getattr(attr, "bull_signal", ""):
            a_lines.append(f"<font color='green'>**▲ {ui['bull']}**</font>：{_esc_md(attr.bull_signal)}")
        if getattr(attr, "bear_signal", ""):
            a_lines.append(f"<font color='red'>**▼ {ui['bear']}**</font>：{_esc_md(attr.bear_signal)}")
        elems.append({"tag": "markdown", "content": "\n".join(a_lines)})

    # Collapsible secondary details (100% full data preserved without cluttering fold!)
    detail_elems: List[Dict[str, Any]] = []
    if passed_items:
        p_lines = [f"• {_esc_md(it.icon)} {_esc_md(it.text)}" for it in passed_items]
        detail_elems.append({"tag": "markdown", "content": "\n".join(p_lines)})

    kpis = list(getattr(s, "snapshot_items", ()) or ()) + list(getattr(s, "technicals", ()) or ())
    short_kpis = [m for m in kpis if len(str(getattr(m, "value", "") or "")) <= 18]
    long_kpis = [m for m in kpis if len(str(getattr(m, "value", "") or "")) > 18]
    if short_kpis:
        for i in range(0, len(short_kpis), 2):
            pair = short_kpis[i:i + 2]
            cells = [(f"<font color='grey'>{_esc_md(m.label)}</font>\n**{_esc_md(m.value)}**", "grey") for m in pair]
            detail_elems.append(_column_set_row(cells))
    if long_kpis:
        detail_elems.append({
            "tag": "markdown",
            "content": "\n".join(f"**{_esc_md(m.label)}**：{_esc_md(m.value)}" for m in long_kpis),
        })

    financials = list(getattr(s, "financials", ()) or ()) + list(getattr(s, "dividend", ()) or ())
    if financials:
        f_line = " · ".join(f"**{_esc_md(m.label)}** {_esc_md(m.value)}" for m in financials if getattr(m, "value", ""))
        if f_line:
            detail_elems.append({"tag": "markdown", "content": f"**{ui['financials']}**\n{f_line}"})

    catalysts = list(getattr(s, "catalysts", ()) or ())
    if catalysts:
        detail_elems.append({
            "tag": "markdown",
            "content": f"**✨ {ui['catalysts']}**\n" + "\n".join(f"• {_esc_md(c)}" for c in catalysts),
        })

    news_items = list(getattr(s, "news_items", ()) or ())
    if news_items:
        detail_elems.append({
            "tag": "markdown",
            "content": "\n".join(f"**{_esc_md(n.label)}**：{_esc_md(n.value)}" for n in news_items),
        })

    empty_news = _esc_md(getattr(s, "empty_news_disclosure", ""))
    if empty_news:
        detail_elems.append({"tag": "markdown", "content": f"<font color='orange'>{empty_news}</font>"})

    for sec in list(getattr(s, "context_sections", ()) or ()):
        sec_lines = [f"**{_esc_md(sec.title)}**"] + [
            f"• {_esc_md(ln)}" for ln in (getattr(sec, "lines", ()) or ()) if ln
        ]
        if len(sec_lines) > 1:
            detail_elems.append({"tag": "markdown", "content": "\n".join(sec_lines)})

    meta_lines: List[str] = []
    sectors = list(getattr(s, "sectors", ()) or ())
    if sectors:
        meta_lines.append(f"**{ui['boards']}**：" + " / ".join(_esc_md(sec) for sec in sectors))
    sources = _esc_md(getattr(s, "data_sources", ""))
    if sources:
        meta_lines.append(f"<font color='grey'>{ui['sources']}：{sources}</font>")
    if meta_lines:
        detail_elems.append({"tag": "markdown", "content": "\n".join(meta_lines)})

    if detail_elems:
        if nest_details:
            elems.append(_collapsible_panel(ui["details_panel"], detail_elems, expanded=False))
        else:
            elems.extend(detail_elems)

    return elems


def _breadth_elements(breadth: List[Any]) -> List[Dict[str, Any]]:
    elems: List[Dict[str, Any]] = []
    for i in range(0, len(breadth), 2):
        pair = breadth[i:i + 2]
        b_cells: List[Tuple[str, str]] = []
        for m in pair:
            m_tone = getattr(m, "tone", "neutral")
            m_val = _esc_md(m.value)
            val_s = (
                f"<font color='red'>**{m_val}**</font>"
                if m_tone == "up"
                else (f"<font color='green'>**{m_val}**</font>" if m_tone == "down" else f"**{m_val}**")
            )
            b_cells.append((f"<font color='grey'>{_esc_md(m.label)}</font>\n{val_s}", "grey"))
        elems.append(_column_set_row(b_cells))
    return elems


def _index_grid_element(indices: List[Any]) -> Optional[Dict[str, Any]]:
    if not indices:
        return None
    idx_lines: List[str] = []
    for idx in indices:
        tone = getattr(idx, "tone", "neutral")
        color = "red" if tone == "up" else ("green" if tone == "down" else "default")
        chg_esc = _esc_md(idx.change_pct)
        chg_s = (
            f"<font color='{color}'>**{chg_esc}**</font>"
            if (chg_esc and color != "default")
            else f"**{chg_esc}**"
        )
        extras = " · ".join(
            f"{_esc_md(m.label)} {_esc_md(m.value)}"
            for m in (getattr(idx, "extras", ()) or ())
            if m.value
        )
        line = f"**{_esc_md(idx.name)}**  `{_esc_md(idx.close)}`  {chg_s}"
        if extras:
            line += f"\n<font color='grey'>{extras}</font>"
        idx_lines.append(line)
    return {"tag": "markdown", "content": "\n\n".join(idx_lines)}


def _board_grid_element(
    leading: List[Any], lagging: List[Any], board_kind: str, ui: Dict[str, str]
) -> Optional[Dict[str, Any]]:
    if not leading and not lagging:
        return None
    kind = _esc_md(board_kind or "板块")
    cells: List[Tuple[str, str]] = []
    if leading:
        l_txt = (
            f"<text_tag color='red'>{ui['leading']}{kind}</text_tag>\n"
            + "\n".join(f"• {_esc_md(b.name)}  <font color='red'>**{_esc_md(b.change_pct)}**</font>" for b in leading)
        )
        cells.append((l_txt, "grey"))
    if lagging:
        d_txt = (
            f"<text_tag color='green'>{ui['lagging']}{kind}</text_tag>\n"
            + "\n".join(f"• {_esc_md(b.name)}  <font color='green'>**{_esc_md(b.change_pct)}**</font>" for b in lagging)
        )
        cells.append((d_txt, "grey"))
    return _column_set_row(cells)


def _build_market_review_elements(
    mv: Any,
    ui: Dict[str, str],
    *,
    nest_summary: bool = True,
) -> List[Dict[str, Any]]:
    elems: List[Dict[str, Any]] = []

    breadth = list(getattr(mv, "breadth", ()) or ())
    elems.extend(_breadth_elements(breadth))

    indices = list(getattr(mv, "indices", ()) or ())
    index_grid = _index_grid_element(indices)
    if index_grid is not None:
        elems.append(index_grid)

    leading = list(getattr(mv, "leading_boards", ()) or ())
    lagging = list(getattr(mv, "lagging_boards", ()) or ())
    board_kind = _esc_md(getattr(mv, "board_kind_label", "") or "板块")
    board_grid = _board_grid_element(leading, lagging, board_kind, ui)
    if board_grid is not None:
        elems.append(board_grid)

    summary_lines = extract_market_review_summary_lines(
        getattr(mv, "summary_markdown", "") or "",
        skip_title=getattr(mv, "title", ""),
        has_structured_indices=bool(indices),
        has_structured_boards=bool(leading or lagging),
        structured_indices=indices,
        structured_boards=leading + lagging,
    )
    if summary_lines:
        summary_element = {
            "tag": "markdown",
            "content": "\n".join(_esc_md(ln) for ln in summary_lines),
        }
        if nest_summary:
            elems.append(_collapsible_panel(
                ui["market_details_panel"],
                [summary_element],
                expanded=False,
            ))
        else:
            elems.append(summary_element)

    return elems


_MARKET_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_MARKET_RECAP_SUFFIX_RE = re.compile(r"(?:大盘复盘|Market Recap)\s*$")
_MARKET_REGION_MARKER_RE = re.compile(
    r"^\[dsa-market-region\]:\s*#\s*\(([a-z]{2})\)\s*$", re.MULTILINE
)


def _single_market_review_label(markdown_text: str, language: str) -> str:
    """Localized market heading for a single-market recap, from its region marker."""
    match = _MARKET_REGION_MARKER_RE.search(markdown_text or "")
    if not match:
        return ""
    try:
        from src.core.market_review import _get_market_review_market_heading

        return _get_market_review_market_heading(language, match.group(1))
    except Exception:  # noqa: BLE001 - the fold label is cosmetic
        return ""


def _split_market_review_segments(markdown_text: str) -> List[Tuple[str, str]]:
    """Split a multi-market recap into one (market label, body) pair per market."""
    if not markdown_text:
        return []
    lines = markdown_text.split("\n")
    masked = FENCED_CODE_BLOCK_RE.sub(
        lambda match: "\n" * match[0].count("\n"), markdown_text
    ).split("\n")
    starts: List[Tuple[int, str]] = []
    for i, line in enumerate(masked):
        match = _MARKET_H1_RE.match(line)
        if not match:
            continue
        label = match[1].strip()
        if "🎯" in label or not _MARKET_RECAP_SUFFIX_RE.search(label):
            continue
        starts.append((i, label))
    if len(starts) < 2:
        return []

    bounds = [start for start, _ in starts[1:]] + [len(lines)]
    segments: List[Tuple[str, str]] = []
    for (start, label), end in zip(starts, bounds):
        body_lines = lines[start + 1:end]
        while body_lines:
            tail = body_lines[-1].strip()
            if tail in {"", "---"} or tail.startswith(("> 以下为下一市场", "> Next market recap")):
                body_lines.pop()
            else:
                break
        while body_lines and re.match(r"^#{1,6}\s+", body_lines[0]) and _MARKET_RECAP_SUFFIX_RE.search(body_lines[0]):
            body_lines.pop(0)
        body = "\n".join(body_lines).strip()
        if body:
            segments.append((label, body))
    return segments


def _market_review_folds(mv: Any, ui: Dict[str, str], stamp: str) -> List[Dict[str, Any]]:
    """One fold per market (or a single fold for a single-market review).

    Each fold carries that market's structured index grid plus the CN
    breadth/board grids; summary tables already covered by those grids are
    omitted so nothing is duplicated, while uncovered tables stay lossless.
    """
    summary = str(getattr(mv, "summary_markdown", "") or "")
    segments = _split_market_review_segments(summary)
    if segments:
        all_indices = list(getattr(mv, "indices", ()) or ())
        leading = list(getattr(mv, "leading_boards", ()) or ())
        lagging = list(getattr(mv, "lagging_boards", ()) or ())
        boards = leading + lagging
        board_names = [b.name for b in boards if getattr(b, "name", "")]
        board_owner = next(
            (i for i, (_, body) in enumerate(segments) if any(n in body for n in board_names)),
            0,
        )
        panels: List[Dict[str, Any]] = []
        for i, (label, body) in enumerate(segments):
            seg_indices = [
                idx for idx in all_indices
                if getattr(idx, "name", "") and idx.name in body
            ]
            include_boards = bool(boards) and i == board_owner
            lines = [
                line for line in extract_market_review_summary_lines(
                    body,
                    skip_title=label,
                    has_structured_indices=bool(seg_indices),
                    has_structured_boards=include_boards,
                    structured_indices=seg_indices,
                    structured_boards=boards,
                )
                if not line.startswith("[dsa-market-region]")
            ]
            elems: List[Dict[str, Any]] = []
            if i == 0:
                elems.extend(_breadth_elements(list(getattr(mv, "breadth", ()) or ())))
            index_grid = _index_grid_element(seg_indices)
            if index_grid is not None:
                elems.append(index_grid)
            if include_boards:
                board_grid = _board_grid_element(
                    leading, lagging, getattr(mv, "board_kind_label", "") or "板块", ui
                )
                if board_grid is not None:
                    elems.append(board_grid)
            if lines:
                elems.append({"tag": "markdown", "content": "\n".join(_esc_md(ln) for ln in lines)})
            if not elems:
                continue
            panels.append(_target_panel(f"{label} · {stamp}", elems))
        if panels:
            return panels

    elements = _build_market_review_elements(mv, ui, nest_summary=False)
    target = _strip_date_prefix(str(getattr(mv, "title", "") or "")) or "大盘复盘"
    market_label = _single_market_review_label(
        summary, getattr(mv, "report_language", "zh")
    )
    if market_label:
        target = market_label
    return [_target_panel(f"{target} · {stamp}", elements)]


def _wrap_card_v2(
    *,
    title: str,
    subtitle: str,
    template: str,
    tags: List[Tuple[str, str]],
    elements: List[Dict[str, Any]],
    web_url: str = "",
    web_cta_label: str = "打开 Web 工作台追问",
    footer: str = "",
    keyword: str = "",
) -> Dict[str, Any]:
    body_elements = list(elements)
    if keyword:
        body_elements.insert(0, {"tag": "markdown", "content": f"<font color='grey'>{keyword}</font>"})
    if web_url:
        body_elements.append({"tag": "hr"})
        body_elements.append({
            "tag": "button",
            "text": {"tag": "plain_text", "content": web_cta_label},
            "type": "primary",
            "behaviors": [{"type": "open_url", "default_url": web_url}],
        })
    if footer:
        body_elements.append({"tag": "hr"})
        body_elements.append({"tag": "markdown", "content": f"<font color='grey'>{footer}</font>"})

    header: Dict[str, Any] = {
        "title": {"tag": "plain_text", "content": title[:100]},
        "template": template,
    }
    if subtitle:
        header["subtitle"] = {"tag": "plain_text", "content": subtitle[:100]}
    if tags:
        header["text_tag_list"] = [
            {
                "tag": "text_tag",
                "text": {"tag": "plain_text", "content": text[:16]},
                "color": color,
            }
            for text, color in tags[:3]
        ]

    return {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": header,
        "body": {"elements": body_elements},
    }


def _card_wire_bytes(card: Dict[str, Any], *, ensure_ascii: bool = True) -> int:
    """Measure serialized JSON bytes (``ensure_ascii=True`` matches ``requests.post(json=...)``)."""
    return len(json.dumps(card, ensure_ascii=ensure_ascii).encode("utf-8"))


def _flatten_card_elements(elements: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Expand ``collapsible_panel`` containers into flat elements for lossless pagination."""
    flat: List[Dict[str, Any]] = []
    for el in elements:
        if el.get("tag") == "collapsible_panel":
            hdr_title = ((el.get("header") or {}).get("title") or {}).get("content", "")
            if hdr_title:
                flat.append({"tag": "markdown", "content": hdr_title})
            flat.extend(el.get("elements") or [])
        else:
            flat.append(el)
    return flat


def _split_oversized_markdown_element(
    el: Dict[str, Any],
    *,
    fits: Callable[[List[Dict[str, Any]]], bool],
) -> Optional[List[Dict[str, Any]]]:
    """Split a single oversized ``markdown`` element by lines so no data is lost."""
    if el.get("tag") != "markdown":
        return None
    lines = str(el.get("content", "") or "").splitlines()
    if len(lines) <= 1:
        return None
    chunks: List[Dict[str, Any]] = []
    cur: List[str] = []
    for ln in lines:
        cand = cur + [ln]
        cand_el = {"tag": "markdown", "content": "\n".join(cand)}
        if fits([cand_el]):
            cur = cand
        elif cur:
            chunks.append({"tag": "markdown", "content": "\n".join(cur)})
            single_el = {"tag": "markdown", "content": ln}
            if not fits([single_el]):
                return None
            cur = [ln]
        else:
            return None
    if cur:
        chunks.append({"tag": "markdown", "content": "\n".join(cur)})
    return chunks or None


def _paginate_card_losslessly(
    *,
    title: str,
    subtitle: str,
    template: str,
    tags: List[Tuple[str, str]],
    elements: List[Dict[str, Any]],
    web_url: str,
    web_cta_label: str,
    footer: str,
    keyword: str,
    max_card_bytes: int,
    size_fn: Callable[[Dict[str, Any]], int],
) -> Optional[List[Dict[str, Any]]]:
    """Build 1+ Card 2.0 payloads within ``max_card_bytes`` with ZERO silent data loss.

    Returns ``None`` if even after splitting elements the card cannot fit within
    ``max_card_bytes`` so the caller can cleanly fall back to Card 1.0.
    """
    single = _wrap_card_v2(
        title=title,
        subtitle=subtitle,
        template=template,
        tags=tags,
        elements=elements,
        web_url=web_url,
        web_cta_label=web_cta_label,
        footer=footer,
        keyword=keyword,
    )
    if size_fn(single) <= max_card_bytes:
        return [single]

    # Normalize elements that exceed a page budget. Whole target folds are kept
    # intact whenever they fit on a page; only an oversized fold is expanded.
    sample_title = f"{title[:90]} (99/99)"

    def _fits_page(page_elems: List[Dict[str, Any]], *, include_tail: bool = True) -> bool:
        probe = _wrap_card_v2(
            title=sample_title,
            subtitle=subtitle,
            template=template,
            tags=tags,
            elements=page_elems,
            web_url=web_url if include_tail else "",
            web_cta_label=web_cta_label,
            footer=footer if include_tail else "",
            keyword=keyword,
        )
        return size_fn(probe) <= max_card_bytes

    atomic_elems: List[Dict[str, Any]] = []
    for el in elements:
        if _fits_page([el], include_tail=True):
            atomic_elems.append(el)
            continue
        expanded = _flatten_card_elements([el]) if el.get("tag") == "collapsible_panel" else [el]
        for sub in expanded:
            if _fits_page([sub], include_tail=True):
                atomic_elems.append(sub)
                continue
            split_els = _split_oversized_markdown_element(
                sub, fits=lambda xs: _fits_page(xs, include_tail=True)
            )
            if not split_els:
                return None
            atomic_elems.extend(split_els)

    if not atomic_elems:
        return None

    pages_elems: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for el in atomic_elems:
        cand = cur + [el]
        if _fits_page(cand, include_tail=True):
            cur = cand
        elif cur:
            pages_elems.append(cur)
            cur = [el]
        else:
            return None
    if cur:
        pages_elems.append(cur)

    total_pages = len(pages_elems)
    out_cards: List[Dict[str, Any]] = []
    for idx, p_elems in enumerate(pages_elems, start=1):
        p_title = f"{title[:90]} ({idx}/{total_pages})" if total_pages > 1 else title
        is_last = idx == total_pages
        card = _wrap_card_v2(
            title=p_title,
            subtitle=subtitle,
            template=template,
            tags=tags if idx == 1 else [],
            elements=p_elems,
            web_url=web_url if is_last else "",
            web_cta_label=web_cta_label,
            footer=footer if is_last else "",
            keyword=keyword,
        )
        if size_fn(card) > max_card_bytes:
            return None
        out_cards.append(card)
    return out_cards


def extract_card_v2_fallback_markdown(card: Dict[str, Any]) -> str:
    """Extract readable Markdown text from a Card 2.0 payload for per-card Card 1.0 fallback."""
    lines: List[str] = []
    header = card.get("header") or {}
    title = ((header.get("title") or {}).get("content") or "").strip()
    subtitle = ((header.get("subtitle") or {}).get("content") or "").strip()
    if title:
        lines.append(f"## {title}")
    if subtitle:
        lines.append(subtitle)

    def _walk(elems: Sequence[Dict[str, Any]]) -> None:
        for el in elems:
            tag = el.get("tag")
            if tag == "markdown":
                txt = _FEISHU_FALLBACK_STRIP_RE.sub("", str(el.get("content", "") or "")).strip()
                if txt:
                    lines.append(txt)
            elif tag == "column_set":
                for col in el.get("columns") or []:
                    _walk(col.get("elements") or [])
            elif tag == "collapsible_panel":
                hdr = _FEISHU_FALLBACK_STRIP_RE.sub(
                    "", ((el.get("header") or {}).get("title") or {}).get("content", "")
                ).strip()
                if hdr:
                    lines.append(hdr)
                _walk(el.get("elements") or [])
            elif tag == "hr":
                lines.append("---")

    _walk((card.get("body") or {}).get("elements") or [])
    return "\n\n".join(lines).strip()


def _dashboard_header_tags(viewmodel: Any, ui: Dict[str, str]) -> List[Tuple[str, str]]:
    tags: List[Tuple[str, str]] = []
    if getattr(viewmodel, "buy_count", 0):
        tags.append((f"{ui['buy_tag']} {viewmodel.buy_count}", "green"))
    if getattr(viewmodel, "hold_count", 0):
        tags.append((f"{ui['hold_tag']} {viewmodel.hold_count}", "orange"))
    if getattr(viewmodel, "sell_count", 0):
        tags.append((f"{ui['sell_tag']} {viewmodel.sell_count}", "red"))
    return tags


def build_feishu_cards_v2(
    viewmodel: Any,
    *,
    web_url: str = "",
    keyword: str = "",
    max_card_bytes: int = 18_500,
    ensure_ascii_budget: bool = True,
) -> List[Dict[str, Any]]:
    """Build one or more Feishu Card JSON 2.0 payloads from a report ViewModel.

    Splits multi-stock dashboards cleanly into per-stock cards (and losslessly
    splits oversized single cards into continuation cards) whenever a card
    would exceed ``max_card_bytes``. Returns ``[]`` if lossless Card 2.0
    encoding cannot fit ``max_card_bytes``, signaling Card 1.0 fallback.
    """
    if viewmodel is None:
        return []

    size_fn = lambda c: _card_wire_bytes(c, ensure_ascii=ensure_ascii_budget)
    lang = str(getattr(viewmodel, "report_language", "zh") or "zh").strip().lower()
    ui = _ui(lang)
    is_dashboard = hasattr(viewmodel, "stocks")
    footer_parts = [
        p for p in (
            getattr(viewmodel, "generated_at", ""),
            ", ".join(getattr(viewmodel, "models_used", ()) or ()),
            getattr(viewmodel, "disclaimer", ""),
        )
        if p
    ]
    footer = " · ".join(footer_parts)

    stamp = _panel_stamp(getattr(viewmodel, "report_date", ""))

    if not is_dashboard:
        elems = _market_review_folds(viewmodel, ui, stamp)
        paged = _paginate_card_losslessly(
            title=_stamp_title(getattr(viewmodel, "title", "大盘复盘")),
            subtitle="",
            template="blue",
            tags=[(getattr(viewmodel, "board_kind_label", "") or "大盘", "blue")],
            elements=elems,
            web_url=web_url,
            web_cta_label=ui["open_web"],
            footer=footer,
            keyword=keyword,
            max_card_bytes=max_card_bytes,
            size_fn=size_fn,
        )
        return paged or []

    stocks = list(getattr(viewmodel, "stocks", ()) or ())
    market_review = getattr(viewmodel, "market_review", None)
    cards: List[Dict[str, Any]] = []

    if market_review is not None:
        mv_stamp = _panel_stamp(getattr(market_review, "report_date", ""))
        mv_pages = _paginate_card_losslessly(
            title=_stamp_title(getattr(market_review, "title", "大盘复盘")),
            subtitle="",
            template="blue",
            tags=[(getattr(market_review, "board_kind_label", "") or "大盘", "blue")],
            elements=_market_review_folds(market_review, ui, mv_stamp),
            web_url="" if stocks else web_url,
            web_cta_label=ui["open_web"],
            footer="" if stocks else footer,
            keyword=keyword,
            max_card_bytes=max_card_bytes,
            size_fn=size_fn,
        )
        if not mv_pages:
            return []
        cards.extend(mv_pages)

    if getattr(viewmodel, "summary_only", False) or not stocks:
        summary_elems = [
            {
                "tag": "markdown",
                "content": (
                    f"{s.signal_emoji} **{s.name} (`{s.code}`)** · {s.signal_text}"
                    + (f" · {ui['score']} {s.sentiment_score}" if s.sentiment_score is not None else "")
                    + (f"\n  <font color='grey'>{s.one_sentence}</font>" if s.one_sentence else "")
                ),
            }
            for s in stocks
        ] or [{"tag": "markdown", "content": getattr(viewmodel, "title", "")}]
        tmpl = "red" if (getattr(viewmodel, "sell_count", 0) or getattr(viewmodel, "alert_count", 0)) else (
            "green" if getattr(viewmodel, "buy_count", 0) else "orange"
        )
        summary_pages = _paginate_card_losslessly(
            title=_stamp_title(getattr(viewmodel, "title", "决策日报")),
            subtitle=getattr(viewmodel, "report_date", ""),
            template=tmpl,
            tags=_dashboard_header_tags(viewmodel, ui),
            elements=summary_elems,
            web_url=web_url,
            web_cta_label=ui["open_web"],
            footer=footer,
            keyword=keyword,
            max_card_bytes=max_card_bytes,
            size_fn=size_fn,
        )
        if not summary_pages:
            return []
        cards.extend(summary_pages)
        return cards

    if len(stocks) == 1:
        s = stocks[0]
        tmpl = "red" if getattr(s, "has_urgent_risk", False) else _ACTION_HEADER_TEMPLATE.get(s.tone, "blue")
        tags = [(s.signal_text, _ACTION_TAG_COLOR.get(s.tone, "blue"))]
        if s.sentiment_score is not None:
            tags.append((f"{ui['score']} {s.sentiment_score}", "blue"))
        if s.position_size:
            tags.append((f"{ui['pos_prefix']} {s.position_size}", "wathet"))
        subtitle = " · ".join(
            p for p in (
                f"{s.current_price} {s.change_pct}".strip(),
                s.trend_prediction,
            )
            if p
        )
        single_pages = _paginate_card_losslessly(
            title=_stamp_title(f"{s.name} ({s.code})"),
            subtitle=subtitle,
            template=tmpl,
            tags=tags,
            elements=[
                _target_panel(
                    _stock_fold_title(s, stamp),
                    _build_stock_elements(s, ui, show_stock_heading=False, nest_details=False),
                )
            ],
            web_url=web_url,
            web_cta_label=ui["open_web"],
            footer=footer,
            keyword=keyword,
            max_card_bytes=max_card_bytes,
            size_fn=size_fn,
        )
        if not single_pages:
            return []
        cards.extend(single_pages)
        return cards

    # Multi-stock dashboard: try combined single card first; split per stock if over byte budget.
    combined_elems: List[Dict[str, Any]] = [
        _target_panel(
            _stock_fold_title(s, stamp),
            _build_stock_elements(s, ui, show_stock_heading=False, nest_details=False),
        )
        for s in stocks
    ]

    tmpl = "red" if (getattr(viewmodel, "sell_count", 0) or getattr(viewmodel, "alert_count", 0)) else (
        "green" if getattr(viewmodel, "buy_count", 0) else "orange"
    )
    combined_card = _wrap_card_v2(
        title=_stamp_title(getattr(viewmodel, "title", "决策日报")),
        subtitle=getattr(viewmodel, "report_date", ""),
        template=tmpl,
        tags=_dashboard_header_tags(viewmodel, ui),
        elements=combined_elems,
        web_url=web_url,
        web_cta_label=ui["open_web"],
        footer=footer,
        keyword=keyword,
    )
    if size_fn(combined_card) <= max_card_bytes:
        cards.append(combined_card)
        return cards

    # Over budget -> clean 1+ card(s) per stock with lossless pagination
    total = len(stocks)
    for idx, s in enumerate(stocks, start=1):
        s_tmpl = "red" if getattr(s, "has_urgent_risk", False) else _ACTION_HEADER_TEMPLATE.get(s.tone, "blue")
        s_tags = [(s.signal_text, _ACTION_TAG_COLOR.get(s.tone, "blue"))]
        if s.sentiment_score is not None:
            s_tags.append((f"{ui['score']} {s.sentiment_score}", "blue"))
        if s.position_size:
            s_tags.append((f"{ui['pos_prefix']} {s.position_size}", "wathet"))
        per_pages = _paginate_card_losslessly(
            title=_stamp_title(f"{s.name} ({s.code}) · {idx}/{total}"),
            subtitle=f"{s.current_price} {s.change_pct}".strip(),
            template=s_tmpl,
            tags=s_tags,
            elements=[
                _target_panel(
                    _stock_fold_title(s, stamp),
                    _build_stock_elements(s, ui, show_stock_heading=False, nest_details=False),
                )
            ],
            web_url=web_url if idx == total else "",
            web_cta_label=ui["open_web"],
            footer=footer if idx == total else "",
            keyword=keyword,
            max_card_bytes=max_card_bytes,
            size_fn=size_fn,
        )
        if not per_pages:
            return []
        cards.extend(per_pages)
    return cards
