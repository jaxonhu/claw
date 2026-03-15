from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class IntradayAnalysisResult:
    code: str
    bar_date: str
    open_price: float
    close_price: float
    high_price: float
    low_price: float
    prev_close_price: float | None
    total_volume: float
    total_turnover: float
    vwap: float | None
    close_vs_vwap_pct: float | None
    change_pct: float | None
    intraday_range_pct: float | None
    close_position: float | None
    first_leg_return_pct: float | None
    second_leg_return_pct: float | None
    strongest_bar_time: str | None
    strongest_bar_return_pct: float | None
    weakest_bar_time: str | None
    weakest_bar_return_pct: float | None
    day_high_time: str | None
    day_low_time: str | None
    opening_range_high: float | None
    opening_range_low: float | None
    trend_label: str
    structure_label: str
    livermore_bias: str
    trading_posture: str
    actionable_signals: list[str]
    bullish_trigger: str
    bearish_trigger: str
    summary: str
    takeaway: str
    next_day_watch: str
    report: str

    def to_dict(self) -> dict:
        data = self.__dict__.copy()
        data["actionable_signals"] = list(self.actionable_signals)
        return data


@dataclass
class MultiDayTrendResult:
    code: str
    start_date: str
    end_date: str
    days_analyzed: int
    trend_state: str
    signal_bias: str
    signals: list[str]
    trading_posture: str
    summary: str
    report: str

    def to_dict(self) -> dict:
        data = self.__dict__.copy()
        data["signals"] = list(self.signals)
        return data


class IntradayAnalyzer:
    def analyze_day(self, day_df: pd.DataFrame) -> IntradayAnalysisResult:
        df = day_df.reset_index().copy()
        if df.empty:
            raise ValueError("No intraday bars available for analysis")

        first = df.iloc[0]
        last = df.iloc[-1]
        bar_date = str(first["bar_date"]) if "bar_date" in df.columns else str(pd.to_datetime(first["time_key"]).date())
        prev_close = self._safe_float(first.get("last_close"))
        open_price = self._safe_float(first["open"])
        close_price = self._safe_float(last["close"])
        high_price = self._safe_float(df["high"].max())
        low_price = self._safe_float(df["low"].min())
        total_volume = self._safe_float(df["volume"].sum())
        total_turnover = self._safe_float(df["turnover"].sum())
        vwap = (total_turnover / total_volume) if total_volume else None
        close_vs_vwap_pct = ((close_price - vwap) / vwap * 100) if vwap else None

        benchmark = prev_close if prev_close else open_price
        change_pct = ((close_price - benchmark) / benchmark * 100) if benchmark else None
        intraday_range_pct = ((high_price - low_price) / benchmark * 100) if benchmark else None
        close_position = ((close_price - low_price) / (high_price - low_price)) if high_price != low_price else 0.5

        df["bar_return_pct"] = ((df["close"] - df["open"]) / df["open"]) * 100
        strongest = df.loc[df["bar_return_pct"].idxmax()]
        weakest = df.loc[df["bar_return_pct"].idxmin()]
        day_high_row = df.loc[df["high"].idxmax()]
        day_low_row = df.loc[df["low"].idxmin()]

        opening_window = df.head(min(6, len(df)))
        opening_range_high = self._safe_float(opening_window["high"].max())
        opening_range_low = self._safe_float(opening_window["low"].min())

        first_leg_df, second_leg_df = self._split_sessions(df)
        first_leg_return_pct = self._leg_return_pct(first_leg_df.iloc[0]["open"], first_leg_df.iloc[-1]["close"]) if not first_leg_df.empty else None
        second_leg_return_pct = self._leg_return_pct(second_leg_df.iloc[0]["open"], second_leg_df.iloc[-1]["close"]) if not second_leg_df.empty else None

        trend_label = self._infer_trend_label(change_pct, close_position, close_vs_vwap_pct)
        structure_label = self._infer_structure_label(first_leg_return_pct, second_leg_return_pct)
        livermore_bias = self._infer_livermore_bias(trend_label, structure_label, close_position, close_vs_vwap_pct)
        trading_posture = self._infer_trading_posture(trend_label, structure_label, livermore_bias)
        actionable_signals = self._extract_actionable_signals(
            df=df,
            trend_label=trend_label,
            structure_label=structure_label,
            livermore_bias=livermore_bias,
            vwap=vwap,
            opening_range_high=opening_range_high,
            opening_range_low=opening_range_low,
            high_price=high_price,
            low_price=low_price,
            close_price=close_price,
            close_position=close_position,
        )
        bullish_trigger, bearish_trigger = self._build_trigger_plan(
            vwap=vwap,
            opening_range_high=opening_range_high,
            opening_range_low=opening_range_low,
            high_price=high_price,
            low_price=low_price,
        )

        summary = self._build_summary(
            code=str(first["code"]),
            bar_date=bar_date,
            change_pct=change_pct,
            close_position=close_position,
            close_vs_vwap_pct=close_vs_vwap_pct,
            trend_label=trend_label,
            structure_label=structure_label,
            livermore_bias=livermore_bias,
        )
        takeaway = self._build_takeaway(
            trend_label=trend_label,
            structure_label=structure_label,
            strongest_bar_time=str(strongest["bar_time"]),
            strongest_bar_return_pct=self._safe_float(strongest["bar_return_pct"]),
            weakest_bar_time=str(weakest["bar_time"]),
            weakest_bar_return_pct=self._safe_float(weakest["bar_return_pct"]),
            trading_posture=trading_posture,
        )
        next_day_watch = self._build_next_day_watch(
            trend_label=trend_label,
            structure_label=structure_label,
            livermore_bias=livermore_bias,
            high_price=high_price,
            low_price=low_price,
            vwap=vwap,
            opening_range_high=opening_range_high,
            opening_range_low=opening_range_low,
        )
        report = self._build_report(
            code=str(first["code"]),
            bar_date=bar_date,
            summary=summary,
            open_price=open_price,
            close_price=close_price,
            high_price=high_price,
            low_price=low_price,
            change_pct=change_pct,
            intraday_range_pct=intraday_range_pct,
            vwap=vwap,
            close_vs_vwap_pct=close_vs_vwap_pct,
            first_leg_return_pct=first_leg_return_pct,
            second_leg_return_pct=second_leg_return_pct,
            trend_label=trend_label,
            structure_label=structure_label,
            livermore_bias=livermore_bias,
            trading_posture=trading_posture,
            strongest_bar_time=str(strongest["bar_time"]),
            strongest_bar_return_pct=self._safe_float(strongest["bar_return_pct"]),
            weakest_bar_time=str(weakest["bar_time"]),
            weakest_bar_return_pct=self._safe_float(weakest["bar_return_pct"]),
            day_high_time=str(day_high_row["bar_time"]),
            day_low_time=str(day_low_row["bar_time"]),
            opening_range_high=opening_range_high,
            opening_range_low=opening_range_low,
            actionable_signals=actionable_signals,
            bullish_trigger=bullish_trigger,
            bearish_trigger=bearish_trigger,
            takeaway=takeaway,
            next_day_watch=next_day_watch,
        )

        return IntradayAnalysisResult(
            code=str(first["code"]),
            bar_date=bar_date,
            open_price=open_price,
            close_price=close_price,
            high_price=high_price,
            low_price=low_price,
            prev_close_price=prev_close,
            total_volume=total_volume,
            total_turnover=total_turnover,
            vwap=vwap,
            close_vs_vwap_pct=close_vs_vwap_pct,
            change_pct=change_pct,
            intraday_range_pct=intraday_range_pct,
            close_position=close_position,
            first_leg_return_pct=first_leg_return_pct,
            second_leg_return_pct=second_leg_return_pct,
            strongest_bar_time=str(strongest["bar_time"]),
            strongest_bar_return_pct=self._safe_float(strongest["bar_return_pct"]),
            weakest_bar_time=str(weakest["bar_time"]),
            weakest_bar_return_pct=self._safe_float(weakest["bar_return_pct"]),
            day_high_time=str(day_high_row["bar_time"]),
            day_low_time=str(day_low_row["bar_time"]),
            opening_range_high=opening_range_high,
            opening_range_low=opening_range_low,
            trend_label=trend_label,
            structure_label=structure_label,
            livermore_bias=livermore_bias,
            trading_posture=trading_posture,
            actionable_signals=actionable_signals,
            bullish_trigger=bullish_trigger,
            bearish_trigger=bearish_trigger,
            summary=summary,
            takeaway=takeaway,
            next_day_watch=next_day_watch,
            report=report,
        )

    def _split_sessions(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        time_series = pd.to_datetime(df["time_key"])
        gaps = time_series.diff().dt.total_seconds().div(60)
        gap_idx = gaps[gaps > 10].index.tolist()
        if gap_idx:
            split_idx = gap_idx[0]
            return df.iloc[:split_idx].copy(), df.iloc[split_idx:].copy()
        split_idx = max(len(df) // 2, 1)
        return df.iloc[:split_idx].copy(), df.iloc[split_idx:].copy()

    def _leg_return_pct(self, start_price, end_price) -> float | None:
        start = self._safe_float(start_price)
        end = self._safe_float(end_price)
        if not start:
            return None
        return (end - start) / start * 100

    def _infer_trend_label(self, change_pct: float | None, close_position: float | None, close_vs_vwap_pct: float | None) -> str:
        if change_pct is None or close_position is None:
            return "neutral"
        if change_pct >= 1.0 and close_position >= 0.67 and (close_vs_vwap_pct is None or close_vs_vwap_pct >= 0):
            return "bullish"
        if change_pct <= -1.0 and close_position <= 0.33 and (close_vs_vwap_pct is None or close_vs_vwap_pct <= 0):
            return "bearish"
        if abs(change_pct) < 0.5 and 0.33 <= close_position <= 0.67:
            return "range"
        return "mixed"

    def _infer_structure_label(self, first_leg_return_pct: float | None, second_leg_return_pct: float | None) -> str:
        if first_leg_return_pct is None:
            return "structure_unknown"
        if second_leg_return_pct is None:
            return "single_session"
        if first_leg_return_pct >= 0.3 and second_leg_return_pct >= 0.3:
            return "先强后强"
        if first_leg_return_pct <= -0.3 and second_leg_return_pct <= -0.3:
            return "先弱后弱"
        if first_leg_return_pct >= 0.3 and second_leg_return_pct <= -0.3:
            return "先强后弱"
        if first_leg_return_pct <= -0.3 and second_leg_return_pct >= 0.3:
            return "先弱后强"
        return "震荡分歧"

    def _infer_livermore_bias(
        self,
        trend_label: str,
        structure_label: str,
        close_position: float | None,
        close_vs_vwap_pct: float | None,
    ) -> str:
        if trend_label == "bullish" and structure_label in {"先强后强", "先弱后强"}:
            return "上涨延续尝试"
        if trend_label == "bearish" and structure_label in {"先弱后弱", "先强后弱"}:
            return "回撤走弱 / 分发迹象"
        if structure_label == "先弱后强" and (close_vs_vwap_pct is not None and close_vs_vwap_pct >= 0):
            return "回撤后修复，等待确认"
        if structure_label == "先强后弱" and (close_vs_vwap_pct is not None and close_vs_vwap_pct <= 0):
            return "冲高回落，谨防分发"
        if trend_label == "range":
            return "整理等待突破"
        if close_position is not None and 0.33 <= close_position <= 0.67:
            return "震荡中的方向选择"
        return "方向未定，仍需确认"

    def _infer_trading_posture(self, trend_label: str, structure_label: str, livermore_bias: str) -> str:
        if livermore_bias == "上涨延续尝试":
            return "可轻仓顺势，优先等回踩确认，不追离均价太远的位置"
        if livermore_bias in {"回撤走弱 / 分发迹象", "冲高回落，谨防分发"}:
            return "以防守为主，不急着抄底，先等真正止跌确认"
        if livermore_bias == "回撤后修复，等待确认":
            return "可轻仓试探，但前提是次日不能重新跌回弱势区"
        if livermore_bias == "整理等待突破":
            return "先观察突破或跌破，不必在区间中间反复交易"
        if structure_label == "震荡分歧":
            return "更适合观望，等结构更清晰再出手"
        return "控制仓位，等市场先给出更明确的确认信号"

    def _build_summary(
        self,
        code: str,
        bar_date: str,
        change_pct: float | None,
        close_position: float | None,
        close_vs_vwap_pct: float | None,
        trend_label: str,
        structure_label: str,
        livermore_bias: str,
    ) -> str:
        trend_text = {
            "bullish": "日内偏强",
            "bearish": "日内偏弱",
            "range": "日内更像震荡整理",
            "mixed": "日内有方向但一致性一般",
            "neutral": "日内方向不明",
        }[trend_label]
        change_text = f"{change_pct:.2f}%" if change_pct is not None else "N/A"
        close_pos_text = f"{close_position:.2%}" if close_position is not None else "N/A"
        vwap_text = f"收盘相对 VWAP {close_vs_vwap_pct:+.2f}%" if close_vs_vwap_pct is not None else "VWAP 不可用"
        return f"{code} {bar_date}：{trend_text}，结构上属于“{structure_label}”，Livermore 视角更像“{livermore_bias}”，全日涨跌幅 {change_text}，收盘位置 {close_pos_text}，{vwap_text}。"

    def _build_takeaway(
        self,
        trend_label: str,
        structure_label: str,
        strongest_bar_time: str,
        strongest_bar_return_pct: float | None,
        weakest_bar_time: str,
        weakest_bar_return_pct: float | None,
        trading_posture: str,
    ) -> str:
        strong_text = f"最强 5 分钟 bar 在 {strongest_bar_time}（{strongest_bar_return_pct:.2f}%）" if strongest_bar_return_pct is not None else "最强 bar 不可用"
        weak_text = f"最弱 5 分钟 bar 在 {weakest_bar_time}（{weakest_bar_return_pct:.2f}%）" if weakest_bar_return_pct is not None else "最弱 bar 不可用"

        if structure_label == "先强后弱":
            structure_comment = "早段冲高但后续承接不足，更像拉高后回吐。"
        elif structure_label == "先弱后强":
            structure_comment = "早段承压，后段出现修复，说明低位有承接。"
        elif structure_label == "先强后强":
            structure_comment = "从前段到后段都维持强势，属于比较干净的顺势日。"
        elif structure_label == "先弱后弱":
            structure_comment = "从前段到后段都偏弱，资金更像持续流出。"
        else:
            structure_comment = "日内来回拉扯，主导方向并不够干净。"

        bias_comment = {
            "bullish": "如果次日还能稳住 VWAP 上方，强势延续概率更高。",
            "bearish": "这种日子更像弱势整理或分发，不宜轻易抢反弹。",
            "range": "这种日子更适合等突破后再跟，而不是在中间反复交易。",
            "mixed": "说明市场有分歧，先看谁能走出真正的强弱。",
            "neutral": "方向感不强，观察优先。",
        }[trend_label]

        return f"{structure_comment}{bias_comment}{strong_text}；{weak_text}。操作上：{trading_posture}。"

    def _build_next_day_watch(
        self,
        trend_label: str,
        structure_label: str,
        livermore_bias: str,
        high_price: float,
        low_price: float,
        vwap: float | None,
        opening_range_high: float | None,
        opening_range_low: float | None,
    ) -> str:
        vwap_text = f"VWAP {vwap:.2f}" if vwap is not None else "VWAP"
        opening_high_text = f"首 30 分钟高点 {opening_range_high:.2f}" if opening_range_high is not None else "首 30 分钟高点"
        opening_low_text = f"首 30 分钟低点 {opening_range_low:.2f}" if opening_range_low is not None else "首 30 分钟低点"

        if livermore_bias == "上涨延续尝试":
            return f"明天重点看能否稳住 {vwap_text} 并尝试突破今日高点 {high_price:.2f}；若突破失败且跌回 {opening_high_text} 下方，说明强度要打折。"
        if livermore_bias in {"回撤走弱 / 分发迹象", "冲高回落，谨防分发"}:
            return f"明天重点看能否收复 {vwap_text}；若不能且再破今日低点 {low_price:.2f}，弱势大概率延续。"
        if livermore_bias == "回撤后修复，等待确认":
            return f"明天重点看能否守住 {vwap_text} 与 {opening_low_text}，若守住并重新向上接近今日高点 {high_price:.2f}，修复才更可信。"
        if livermore_bias == "整理等待突破":
            return f"明天重点看区间选择：向上突破今日高点 {high_price:.2f} 才算转强，向下跌破今日低点 {low_price:.2f} 则偏弱。"
        if structure_label == "震荡分歧":
            return f"明天重点看谁先拿下关键位：上方看今日高点 {high_price:.2f}，下方看今日低点 {low_price:.2f}，中间位置胜率不高。"
        return f"明天先看 {vwap_text} 与今日区间 [{low_price:.2f}, {high_price:.2f}] 的得失，市场需要先给出确认。"

    def _extract_actionable_signals(
        self,
        df: pd.DataFrame,
        trend_label: str,
        structure_label: str,
        livermore_bias: str,
        vwap: float | None,
        opening_range_high: float | None,
        opening_range_low: float | None,
        high_price: float,
        low_price: float,
        close_price: float,
        close_position: float | None,
    ) -> list[str]:
        signals: list[str] = []
        tail = df.iloc[6:].copy() if len(df) > 6 else df.copy()

        if opening_range_high is not None and high_price > opening_range_high and close_price > opening_range_high:
            signals.append(f"有效突破首 30 分钟高点 {opening_range_high:.2f}")
        elif opening_range_high is not None and high_price > opening_range_high and close_price <= opening_range_high:
            signals.append(f"上破首 30 分钟高点 {opening_range_high:.2f} 但收不住，偏假突破")

        if opening_range_low is not None and low_price < opening_range_low and close_price < opening_range_low:
            signals.append(f"有效跌破首 30 分钟低点 {opening_range_low:.2f}")
        elif opening_range_low is not None and low_price < opening_range_low and close_price >= opening_range_low:
            signals.append(f"下破首 30 分钟低点 {opening_range_low:.2f} 后收回，低位有承接")

        if vwap is not None:
            had_above_vwap = not tail[tail["close"] > vwap].empty
            had_below_vwap = not tail[tail["close"] < vwap].empty
            if had_below_vwap and close_price > vwap:
                signals.append(f"尾段重新站回 VWAP {vwap:.2f} 上方")
            if had_above_vwap and close_price < vwap:
                signals.append(f"尾段失守 VWAP {vwap:.2f}")

        if close_position is not None and close_position >= 0.8:
            signals.append("收盘接近日高，说明尾盘承接较强")
        elif close_position is not None and close_position <= 0.2:
            signals.append("收盘接近日低，说明尾盘抛压较重")

        if livermore_bias == "上涨延续尝试":
            signals.append("顺势日，优先找回踩确认而不是追涨")
        elif livermore_bias in {"回撤走弱 / 分发迹象", "冲高回落，谨防分发"}:
            signals.append("弱势 / 分发特征明显，不宜逆势抄底")
        elif structure_label == "先弱后强":
            signals.append("午后修复明显，可留意次日是否延续")

        deduped: list[str] = []
        seen: set[str] = set()
        for signal in signals:
            if signal not in seen:
                seen.add(signal)
                deduped.append(signal)
        return deduped

    def _build_trigger_plan(
        self,
        vwap: float | None,
        opening_range_high: float | None,
        opening_range_low: float | None,
        high_price: float,
        low_price: float,
    ) -> tuple[str, str]:
        bullish_parts: list[str] = []
        bearish_parts: list[str] = []

        if vwap is not None:
            bullish_parts.append(f"先站稳 VWAP {vwap:.2f}")
            bearish_parts.append(f"若持续压在 VWAP {vwap:.2f} 下方")
        if opening_range_high is not None:
            bullish_parts.append(f"再看是否突破首 30 分钟高点 {opening_range_high:.2f}")
        bullish_parts.append(f"更强确认是拿下日高 {high_price:.2f}")

        if opening_range_low is not None:
            bearish_parts.append(f"并跌破首 30 分钟低点 {opening_range_low:.2f}")
        bearish_parts.append(f"弱势延续确认位在日低 {low_price:.2f}")

        return "，".join(bullish_parts), "，".join(bearish_parts)

    def _build_report(
        self,
        code: str,
        bar_date: str,
        summary: str,
        open_price: float,
        close_price: float,
        high_price: float,
        low_price: float,
        change_pct: float | None,
        intraday_range_pct: float | None,
        vwap: float | None,
        close_vs_vwap_pct: float | None,
        first_leg_return_pct: float | None,
        second_leg_return_pct: float | None,
        trend_label: str,
        structure_label: str,
        livermore_bias: str,
        trading_posture: str,
        strongest_bar_time: str,
        strongest_bar_return_pct: float | None,
        weakest_bar_time: str,
        weakest_bar_return_pct: float | None,
        day_high_time: str,
        day_low_time: str,
        opening_range_high: float | None,
        opening_range_low: float | None,
        actionable_signals: list[str],
        bullish_trigger: str,
        bearish_trigger: str,
        takeaway: str,
        next_day_watch: str,
    ) -> str:
        trend_label_cn = {
            "bullish": "偏强",
            "bearish": "偏弱",
            "range": "震荡",
            "mixed": "分歧",
            "neutral": "中性",
        }.get(trend_label, trend_label)

        lines = [
            f"{code} {bar_date} 日内分析",
            summary,
            "",
            "关键指标：",
            f"- Open / Close: {open_price:.2f} / {close_price:.2f}",
            f"- High / Low: {high_price:.2f} / {low_price:.2f}",
            f"- 全日涨跌幅: {change_pct:.2f}%" if change_pct is not None else "- 全日涨跌幅: N/A",
            f"- 日内振幅: {intraday_range_pct:.2f}%" if intraday_range_pct is not None else "- 日内振幅: N/A",
            f"- VWAP: {vwap:.2f}" if vwap is not None else "- VWAP: N/A",
            f"- 收盘相对 VWAP: {close_vs_vwap_pct:+.2f}%" if close_vs_vwap_pct is not None else "- 收盘相对 VWAP: N/A",
            f"- 前半段涨跌幅: {first_leg_return_pct:+.2f}%" if first_leg_return_pct is not None else "- 前半段涨跌幅: N/A",
            f"- 后半段涨跌幅: {second_leg_return_pct:+.2f}%" if second_leg_return_pct is not None else "- 后半段涨跌幅: N/A",
            "",
            "结构判断：",
            f"- 趋势标签: {trend_label_cn}",
            f"- 日内结构: {structure_label}",
            f"- Livermore 判断: {livermore_bias}",
            f"- 日高出现时间: {day_high_time}",
            f"- 日低出现时间: {day_low_time}",
            f"- 首 30 分钟区间: {opening_range_low:.2f} - {opening_range_high:.2f}" if opening_range_high is not None and opening_range_low is not None else "- 首 30 分钟区间: N/A",
            f"- 最强 5 分钟 bar: {strongest_bar_time} ({strongest_bar_return_pct:+.2f}%)" if strongest_bar_return_pct is not None else "- 最强 5 分钟 bar: N/A",
            f"- 最弱 5 分钟 bar: {weakest_bar_time} ({weakest_bar_return_pct:+.2f}%)" if weakest_bar_return_pct is not None else "- 最弱 5 分钟 bar: N/A",
            "",
            "可执行信号：",
        ]

        if actionable_signals:
            for signal in actionable_signals:
                lines.append(f"- {signal}")
        else:
            lines.append("- 暂无特别突出的盘中可执行信号")

        lines.extend(
            [
                "",
                f"做多触发：{bullish_trigger}",
                f"做空 / 防守触发：{bearish_trigger}",
                "",
                f"操作建议：{trading_posture}",
                f"复盘结论：{takeaway}",
                f"明日观察：{next_day_watch}",
            ]
        )
        return "\n".join(lines)

    def _safe_float(self, value):
        if value is None or pd.isna(value):
            return None
        return float(value)


class MultiDayTrendAnalyzer:
    def __init__(self) -> None:
        self.day_analyzer = IntradayAnalyzer()

    def analyze_window(self, window_df: pd.DataFrame) -> MultiDayTrendResult:
        if window_df.empty:
            raise ValueError("No window bars available for analysis")

        date_index = window_df.index.get_level_values("bar_date")
        unique_dates = sorted(date_index.unique().tolist())
        day_results: list[IntradayAnalysisResult] = []
        for bar_date in unique_dates:
            day_df = window_df.loc[bar_date]
            day_results.append(self.day_analyzer.analyze_day(day_df))

        daily = pd.DataFrame([r.to_dict() for r in day_results]).sort_values("bar_date").reset_index(drop=True)
        code = str(daily.iloc[-1]["code"])
        start_date = str(daily.iloc[0]["bar_date"])
        end_date = str(daily.iloc[-1]["bar_date"])
        last = daily.iloc[-1]

        trend_state = self._infer_window_trend_state(daily)
        signals = self._build_signals(daily)
        signal_bias = self._infer_signal_bias(trend_state, signals)
        trading_posture = self._infer_window_posture(signal_bias)
        summary = self._build_window_summary(code, start_date, end_date, trend_state, signal_bias, last)
        report = self._build_window_report(code, start_date, end_date, trend_state, signal_bias, signals, trading_posture, daily)

        return MultiDayTrendResult(
            code=code,
            start_date=start_date,
            end_date=end_date,
            days_analyzed=len(daily),
            trend_state=trend_state,
            signal_bias=signal_bias,
            signals=signals,
            trading_posture=trading_posture,
            summary=summary,
            report=report,
        )

    def _infer_window_trend_state(self, daily: pd.DataFrame) -> str:
        if len(daily) >= 3:
            last = daily.iloc[-1]
            prev = daily.iloc[-2]
            prev2 = daily.iloc[-3]
            if (
                last["close_price"] > prev["close_price"] > prev2["close_price"]
                and last["high_price"] > prev["high_price"] > prev2["high_price"]
                and last["low_price"] > prev["low_price"] > prev2["low_price"]
            ):
                return "上升趋势尝试"
            if (
                last["close_price"] < prev["close_price"] < prev2["close_price"]
                and last["high_price"] < prev["high_price"] < prev2["high_price"]
                and last["low_price"] < prev["low_price"] < prev2["low_price"]
            ):
                return "下降趋势延续"

        if len(daily) >= 2:
            last = daily.iloc[-1]
            prev = daily.iloc[-2]
            if last["high_price"] < prev["high_price"] and last["low_price"] > prev["low_price"]:
                return "区间收缩 / inside day"
            if last["close_price"] > prev["close_price"]:
                return "短线偏强修复"
            if last["close_price"] < prev["close_price"]:
                return "短线偏弱回撤"

        return "震荡过渡"

    def _build_signals(self, daily: pd.DataFrame) -> list[str]:
        signals: list[str] = []
        if len(daily) < 2:
            return signals

        last = daily.iloc[-1]
        prev = daily.iloc[-2]
        prior = daily.iloc[:-1]
        avg_volume = prior["total_volume"].mean() if not prior.empty else None

        if last["close_price"] > prev["high_price"]:
            signals.append("最新收盘突破前一日高点")
        elif last["high_price"] > prev["high_price"] and last["close_price"] <= prev["high_price"]:
            signals.append("盘中突破前高但收不住，注意假突破")

        if last["close_price"] < prev["low_price"]:
            signals.append("最新收盘跌破前一日低点")
        elif last["low_price"] < prev["low_price"] and last["close_price"] >= prev["low_price"]:
            signals.append("盘中跌破前低后收回，说明低位有承接")

        if last["high_price"] < prev["high_price"] and last["low_price"] > prev["low_price"]:
            signals.append("最新一天属于 inside day，波动在收缩")

        if avg_volume and last["total_volume"] > avg_volume * 1.2 and last["close_position"] >= 0.67:
            signals.append("放量收强，说明资金确认度较高")
        if avg_volume and last["total_volume"] > avg_volume * 1.2 and last["close_position"] <= 0.33:
            signals.append("放量收弱，说明抛压较重")

        if len(daily) >= 3:
            last3 = daily.iloc[-3:]
            if all(last3["change_pct"] > 0):
                signals.append("最近 3 天连续收阳，短线动能偏强")
            if all(last3["change_pct"] < 0):
                signals.append("最近 3 天连续走弱，短线压力较大")

        return signals

    def _infer_signal_bias(self, trend_state: str, signals: list[str]) -> str:
        text = " | ".join(signals)
        if "突破前一日高点" in text or "放量收强" in text or "连续收阳" in text:
            return "偏多"
        if "跌破前一日低点" in text or "放量收弱" in text or "连续走弱" in text:
            return "偏空"
        if "inside day" in text or "波动在收缩" in text:
            return "等待突破"
        if "上升趋势尝试" in trend_state:
            return "偏多"
        if "下降趋势延续" in trend_state or "短线偏弱回撤" in trend_state:
            return "偏空"
        return "中性偏观察"

    def _infer_window_posture(self, signal_bias: str) -> str:
        if signal_bias == "偏多":
            return "可以优先盯强势延续，但仍要等关键位确认后再出手"
        if signal_bias == "偏空":
            return "以防守为主，弱势里不抢反弹，先看是否止跌"
        if signal_bias == "等待突破":
            return "更适合等突破 / 跌破后再跟，不必提前下注"
        return "仓位宜轻，观察优先"

    def _build_window_summary(self, code: str, start_date: str, end_date: str, trend_state: str, signal_bias: str, last: pd.Series) -> str:
        return (
            f"{code} {start_date} ~ {end_date}：整体处于“{trend_state}”，当前信号偏向“{signal_bias}”。"
            f"最新一天的 Livermore 判断是“{last['livermore_bias']}”，收盘相对 VWAP {last['close_vs_vwap_pct']:+.2f}%。"
        )

    def _build_window_report(
        self,
        code: str,
        start_date: str,
        end_date: str,
        trend_state: str,
        signal_bias: str,
        signals: list[str],
        trading_posture: str,
        daily: pd.DataFrame,
    ) -> str:
        lines = [
            f"{code} {start_date} ~ {end_date} 多日趋势分析",
            f"趋势状态：{trend_state}",
            f"信号偏向：{signal_bias}",
            "",
            "最近各日摘要：",
        ]

        for _, row in daily.tail(5).iterrows():
            lines.append(
                f"- {row['bar_date']}: 涨跌幅 {row['change_pct']:+.2f}%，结构 {row['structure_label']}，"
                f"Livermore 判断 {row['livermore_bias']}，收盘相对 VWAP {row['close_vs_vwap_pct']:+.2f}%"
            )

        lines.append("")
        lines.append("关键信号：")
        if signals:
            for signal in signals:
                lines.append(f"- {signal}")
        else:
            lines.append("- 暂无特别突出的连续信号，更多像震荡中的过渡阶段")

        lines.append("")
        lines.append(f"操作建议：{trading_posture}")
        return "\n".join(lines)
