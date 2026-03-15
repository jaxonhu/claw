from __future__ import annotations

from dataclasses import dataclass

from .analysis import IntradayAnalysisResult, MultiDayTrendResult


@dataclass
class TradingBriefingResult:
    code: str
    focus_date: str
    lookback_start: str
    lookback_end: str
    headline: str
    tactical_bias: str
    report: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class TradingBriefingBuilder:
    def build(
        self,
        day_result: IntradayAnalysisResult,
        window_result: MultiDayTrendResult,
    ) -> TradingBriefingResult:
        tactical_bias = self._infer_tactical_bias(day_result, window_result)
        headline = self._build_headline(day_result, window_result, tactical_bias)
        report = self._build_report(day_result, window_result, tactical_bias, headline)
        return TradingBriefingResult(
            code=day_result.code,
            focus_date=day_result.bar_date,
            lookback_start=window_result.start_date,
            lookback_end=window_result.end_date,
            headline=headline,
            tactical_bias=tactical_bias,
            report=report,
        )

    def _infer_tactical_bias(self, day_result: IntradayAnalysisResult, window_result: MultiDayTrendResult) -> str:
        if window_result.signal_bias == "偏多" and day_result.livermore_bias in {"上涨延续尝试", "回撤后修复，等待确认"}:
            return "偏多，但要等关键位确认"
        if window_result.signal_bias == "偏空" and day_result.livermore_bias in {"回撤走弱 / 分发迹象", "冲高回落，谨防分发"}:
            return "偏空，防守优先"
        if window_result.signal_bias == "等待突破":
            return "先等突破 / 跌破，不抢中间位置"
        return "中性偏观察"

    def _build_headline(
        self,
        day_result: IntradayAnalysisResult,
        window_result: MultiDayTrendResult,
        tactical_bias: str,
    ) -> str:
        return (
            f"{day_result.code}：多日状态为“{window_result.trend_state}”，"
            f"最新日内结构为“{day_result.structure_label}”，"
            f"当前战术倾向：{tactical_bias}。"
        )

    def _build_report(
        self,
        day_result: IntradayAnalysisResult,
        window_result: MultiDayTrendResult,
        tactical_bias: str,
        headline: str,
    ) -> str:
        lines = [
            f"{day_result.code} 统一交易 Briefing",
            headline,
            "",
            "单日视角：",
            f"- 日期：{day_result.bar_date}",
            f"- Livermore 判断：{day_result.livermore_bias}",
            f"- 日内结构：{day_result.structure_label}",
            f"- 收盘相对 VWAP：{day_result.close_vs_vwap_pct:+.2f}%" if day_result.close_vs_vwap_pct is not None else "- 收盘相对 VWAP：N/A",
            "- 盘中可执行信号：",
            *( [f"  - {signal}" for signal in day_result.actionable_signals[:4]] if day_result.actionable_signals else ["  - 暂无特别突出的盘中信号"] ),
            f"- 做多触发：{day_result.bullish_trigger}",
            f"- 做空 / 防守触发：{day_result.bearish_trigger}",
            f"- 明日观察：{day_result.next_day_watch}",
            "",
            "多日视角：",
            f"- 区间：{window_result.start_date} ~ {window_result.end_date}",
            f"- 趋势状态：{window_result.trend_state}",
            f"- 信号偏向：{window_result.signal_bias}",
        ]

        if window_result.signals:
            lines.append("- 关键连续信号：")
            for signal in window_result.signals:
                lines.append(f"  - {signal}")
        else:
            lines.append("- 关键连续信号：暂无明显连续信号")

        lines.extend(
            [
                "",
                f"多日策略：{window_result.trading_posture}",
                f"日内策略：{day_result.trading_posture}",
                f"当前战术倾向：{tactical_bias}",
            ]
        )
        return "\n".join(lines)
