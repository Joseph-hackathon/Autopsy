import math
from typing import Dict, Any, List

class AIFStatisticalEngine:
    """
    AIF-01: Temporal Failure Reconstruction & Change-Point Statistical Engine.
    Detects when the normal equilibrium state of an asset broke across 
    Volume, Price, Liquidity, and Interaction velocity.
    """
    @staticmethod
    def detect_change_points(drawdown_90d: float, drawdown_30d: float, turnover: float, series=None) -> List[Dict[str, Any]]:
        """3.0: with a daily close series (CMC OHLCV), find the single most likely mean-shift in log returns
        (max |CUSUM|) and report pre/post drift. Without a series, describe only what the window changes show."""
        points: List[Dict[str, Any]] = []
        closes = [r for r in (series or []) if r.get("close")]
        if len(closes) >= 20:
            rets = [math.log(b["close"] / a["close"]) for a, b in zip(closes, closes[1:]) if a["close"] > 0 and b["close"] > 0]
            n = len(rets)
            mean = sum(rets) / n
            cum, best_i, best_v = 0.0, 0, 0.0
            for i, r in enumerate(rets):
                cum += r - mean
                if abs(cum) > best_v:
                    best_v, best_i = abs(cum), i
            pre, post = rets[: best_i + 1], rets[best_i + 1:]
            if len(pre) >= 5 and len(post) >= 5:
                mpre, mpost = sum(pre) / len(pre), sum(post) / len(post)
                sd = (sum((r - mean) ** 2 for r in rets) / (n - 1)) ** 0.5 or 1e-9
                shift_sd = abs(mpost - mpre) / (sd / math.sqrt(min(len(pre), len(post))))
                points.append({
                    "phase": "Detected regime change", "timing": closes[best_i + 1]["t"],
                    "signal": "Mean shift in daily log returns (CUSUM)",
                    "confidence": "Observed" if shift_sd >= 2.5 else "Weak",
                    "description": f"Average daily return moved from {100 * mpre:+.2f}% to {100 * mpost:+.2f}% around {closes[best_i + 1]['t']} "
                                   f"(shift = {shift_sd:.1f} standard errors over {n} days).",
                    "status": "LIVE_DATA",
                })
                return points
        if drawdown_90d < -40.0:
            points.append({"phase": "90d decline", "timing": "last 90 days", "signal": "Window change",
                           "confidence": "Observed", "status": "LIVE_DATA",
                           "description": f"Price changed {drawdown_90d:.1f}% over 90 days. No daily series available to date the break."})
        if drawdown_30d < -25.0:
            points.append({"phase": "30d decline", "timing": "last 30 days", "signal": "Window change",
                           "confidence": "Observed", "status": "LIVE_DATA",
                           "description": f"Price changed {drawdown_30d:.1f}% over 30 days; 24h turnover is {turnover:.2f}% of market cap."})
        if not points:
            points.append({"phase": "No material break", "timing": "current", "signal": "Window changes within normal range",
                           "confidence": "Observed", "status": "LIVE_DATA",
                           "description": "90d and 30d changes do not indicate a structural break."})
        return points


class AIFNetworkDependencyEngine:
    """
    AIF-02: Cross-Domain Dependency & Graph Fragility Analysis.
    Evaluates concentration risk across Liquidity Providers (LPs), single-bridge reliance,
    oracle vulnerabilities, and multi-sig administrative centralization.
    """
    @staticmethod
    def evaluate_dependencies(liquidity: Dict[str, Any], security: Dict[str, Any]) -> Dict[str, Any]:
        """3.0: fragility from measured pool concentration and holder concentration only."""
        cur = (liquidity or {}).get("current") or {}
        pools = cur.get("pool_count")
        top_share = cur.get("top_pool_share_pct")
        top10 = (security or {}).get("top10_holder_pct")
        parts = []
        if top_share is not None:
            parts.append(("pool_concentration", 0.5, float(top_share)))
        if pools:
            parts.append(("pool_count", 0.2, max(0.0, min(100.0, (10 - pools) * 10.0))))
        if top10 is not None:
            parts.append(("holder_concentration", 0.3, float(min(100.0, top10))))
        if not parts:
            return {"fragility_score": None, "status": "DATA_UNAVAILABLE", "critical_nodes": [],
                    "explanation": "Needs DEX pool or holder-distribution data."}
        wsum = sum(w for _, w, _ in parts)
        score = sum(w * v for _, w, v in parts) / wsum
        nodes = []
        if top_share is not None and top_share >= 70:
            nodes.append({"node_type": "Single-Pool Dependency", "risk_level": "CRITICAL" if top_share >= 90 else "HIGH",
                          "description": f"{top_share:.1f}% of observed DEX liquidity sits in one pool ({pools} pool(s) total)."})
        if top10 is not None and top10 >= 50:
            nodes.append({"node_type": "Holder Concentration", "risk_level": "HIGH" if top10 >= 70 else "ELEVATED",
                          "description": f"Top-10 addresses hold {top10:.1f}% of supply (GoPlus; includes exchange and contract wallets)."})
        if not nodes:
            nodes.append({"node_type": "Dispersed Liquidity & Holders", "risk_level": "LOW",
                          "description": "No single pool or holder cluster dominates the measured data."})
        return {
            "fragility_score": round(score, 1),
            "estimated_top_lp_concentration": f"{top_share:.1f}%" if top_share is not None else "n/a",
            "components": [{"name": n, "weight": w, "value": round(v, 1)} for n, w, v in parts],
            "critical_nodes": nodes,
            "status": "EXTREME FRAGILITY" if score > 70 else ("ELEVATED RISK" if score > 40 else "BALANCED"),
        }


class AIFStateTransitionEngine:
    """
    AIF-03: Multidimensional State Transition & Cross-Domain Divergence.
    Constructs a 6D State Vector x_t = [L_t, U_t, D_t, R_t, C_t, G_t] and computes
    Cross-Domain Divergence (e.g. Synthetic Volume vs. True On-Chain User Coma).
    """
    @staticmethod
    def compute_state_and_divergence(vitals: Dict[str, Any], cmc_volume_24h: float, dex_volume_24h=None) -> Dict[str, Any]:
        """3.0: state vector from available organs (None = not measured); divergence compares CMC-reported
        aggregate volume with DEX-observed volume. A gap means activity is CEX-dominated or under-indexed;
        it is NOT evidence of wash trading on its own."""
        def health(k):
            v = vitals.get(k)
            return None if v is None else round(max(0, 100 - v) / 100.0, 3)
        state_vector = {
            "L_t (Liquidity Health)": health("liquidity"),
            "U_t (Trading Activity)": health("trading"),
            "D_t (Dev / Operational Continuity)": health("development"),
            "R_t (Economics / TVL)": health("economics"),
            "C_t (Holder Distribution)": health("holders"),
            "G_t (Access / Pairs)": health("access"),
        }
        if dex_volume_24h is None or not cmc_volume_24h:
            return {"state_vector": state_vector, "cross_domain_divergence_score": None, "divergence_anomaly": "NOT_MEASURED",
                    "divergence_narrative": "DEX volume unavailable, so CMC aggregate volume cannot be cross-checked."}
        dex_share = min(1.0, dex_volume_24h / cmc_volume_24h)
        score = round((1 - dex_share) * 100, 1)
        if vitals.get("market") is not None and vitals.get("liquidity") is not None and vitals["market"] > 75 and vitals["liquidity"] < 40:
            anomaly, text = "PANIC_CAPITULATION_DIVERGENCE", "Price fell sharply while measured DEX liquidity stayed comparatively deep (possible capitulation rather than structural failure)."
        elif dex_share < 0.05:
            anomaly, text = "CEX_DOMINATED_VOLUME", f"Only {dex_share:.1%} of CMC-reported 24h volume is visible on indexed DEX pools; activity is CEX-dominated or the pools are not indexed. Not by itself evidence of wash trading."
        else:
            anomaly, text = "COHERENT", f"{dex_share:.1%} of CMC-reported volume is visible on DEX pools; reported and on-chain activity are broadly consistent."
        return {"state_vector": state_vector, "cross_domain_divergence_score": score, "dex_volume_share_pct": round(dex_share * 100, 2),
                "divergence_anomaly": anomaly, "divergence_narrative": text}


class AIFCounterfactualEngine:
    """
    AIF-04: Counterfactual Failure & Macro Environmental Decomposition.
    Disentangles External Macro Market Shocks (BTC/ETH general market drawdown)
    from Internal Protocol Endogenous Failure (Alpha Drawdown).
    """
    @classmethod
    def decompose_failure_origin(cls, token_pct_90d: float, token_pct_30d: float, shutdown_flag: bool,
                                 benchmark_90d=None, benchmark_label: str = "market benchmark") -> Dict[str, Any]:
        # 3.0: the benchmark is the measured CMC market benchmark for the same window, never a constant.
        if benchmark_90d is None:
            return {
                "primary_origin": "UNDETERMINED",
                "status": "DATA_UNAVAILABLE",
                "explanation": "No measured market benchmark for the 90d window (requires CMC listings/quotes). "
                               "Macro vs endogenous decomposition is not computed without it.",
            }
        MACRO = float(benchmark_90d)
        macro_impact_pct = max(MACRO, token_pct_90d) if token_pct_90d < 0 else 0.0
        endogenous_alpha_drop = min(0.0, token_pct_90d - MACRO)

        total_drop = abs(token_pct_90d) if token_pct_90d < 0 else 1.0
        endogenous_ratio = (abs(endogenous_alpha_drop) / max(total_drop, 1.0)) * 100.0 if total_drop > 0 else 0.0

        if shutdown_flag or endogenous_ratio > 70.0:
            primary_origin = "ENDOGENOUS_PROTOCOL_FAILURE"
            explanation = f"About {endogenous_ratio:.0f}% of the 90d decline is in excess of the {benchmark_label}. The excess is associated with project-specific factors (association, not proof of cause)."
        elif endogenous_ratio < 30.0:
            primary_origin = "EXOGENOUS_MACRO_SHOCK"
            explanation = f"The 90d decline largely tracks the {benchmark_label}; little excess decline to attribute to the project."
        else:
            primary_origin = "COMPOUNDED_MACRO_AND_INTERNAL"
            explanation = f"The decline is partly shared with the {benchmark_label} and partly in excess of it."

        return {
            "primary_origin": primary_origin,
            "endogenous_failure_contribution": f"{endogenous_ratio:.1f}%",
            "macro_market_contribution": f"{max(0, 100 - endogenous_ratio):.1f}%",
            "endogenous_excess_drawdown": f"{endogenous_alpha_drop:.1f}%",
            "macro_benchmark_drawdown": f"{MACRO:.1f}%",
            "benchmark": benchmark_label,
            "status": "LIVE_DATA",
            "explanation": explanation
        }


class AIFSurvivalKnowledgeEngine:
    """
    AIF-05: Historical Case Matching & Survival Intelligence Generator.
    Compares the subject against historical collapse archives (Blast, Terra, FTX, SafeMoon, Route)
    and extracts actionable survival engineering strategies for future web3 builders.
    """
    CASE_ARCHIVES = [
        {
            "target": "BLAST",
            "name": "Blast L2",
            "archetype": "Incentive Exhaustion & Infrastructure Insolvency",
            "lead_vector": "Official Sunset Tweet + Blastscan Tx Freeze",
            "signature": [-85.0, -99.8, 98.0], # [Price drop, Tx decay, Dev score]
            "survival_lesson": "Points-driven user acquisition creates predatory mercenaries. Protocols must secure organic gas fee capture before seasonal airdrop incentives sunset."
        },
        {
            "target": "ROUTE",
            "name": "Router Protocol (V1)",
            "archetype": "Economic Unsustainability & Contract Deprecation",
            "lead_vector": "Infra Cost Deficit + V2 Contract Migration",
            "signature": [-87.0, -99.9, 90.0],
            "survival_lesson": "When migrating smart contracts, legacy LP liquidity drains rapidly. Formal automated lockup bridges must precede exchange ticker sunsetting."
        },
        {
            "target": "SAFEMOON",
            "name": "SafeMoon",
            "archetype": "Liquidity Drain & Ponzi Tokenomics",
            "lead_vector": "DOJ Indictment + Pool Zeroing",
            "signature": [-99.9, -99.9, 95.0],
            "survival_lesson": "Reflective taxation mechanics incentivize immediate dump upon momentum stalls. Transparent multi-sig treasury governance is mandatory."
        },
        {
            "target": "LUNA",
            "name": "Terra (LUNC)",
            "archetype": "Algorithmic Depeg Hyper-Inflation Spiral",
            "lead_vector": "Anchor Deposit Drain + Unlimited Minting",
            "signature": [-99.9, -99.9, 100.0],
            "survival_lesson": "Endogenous algorithmic collateral guarantees catastrophic insolvency during asymmetric bank runs. Exogenous reserve ratios must be enforced."
        },
        {
            "target": "FTT",
            "name": "FTX Token",
            "archetype": "Centralized Solvency Fraud & Collateral Rehypothecation",
            "lead_vector": "Balance Sheet Leak + Bank Run Liquidation",
            "signature": [-99.5, -98.0, 95.0],
            "survival_lesson": "Using native unbacked governance tokens as balance sheet collateral against real liabilities triggers instantaneous corporate bankruptcy."
        }
    ]

    @classmethod
    def match_historical_case_and_extract_lessons(
        cls,
        symbol: str,
        pct_90d: float,
        tx_decay: float,
        dev_score: float,
        failure_type: str
    ) -> Dict[str, Any]:
        # Compute Euclidean distance against archetype signatures
        # 3.0: tx_decay is only used when it was measured on-chain; otherwise match on price + operational status.
        norm_tx_decay = tx_decay * 100.0 if tx_decay is not None else None
        
        best_match = cls.CASE_ARCHIVES[0]
        min_dist = float("inf")
        
        for case in cls.CASE_ARCHIVES:
            sig = case["signature"]
            tx_term = (norm_tx_decay - sig[1])**2 if norm_tx_decay is not None else 0.0
            dist = math.sqrt((pct_90d - sig[0])**2 + tx_term + ((dev_score or 0) - sig[2])**2)
            if dist < min_dist:
                min_dist = dist
                best_match = case
                
        similarity_pct = max(35.0, min(99.2, 100.0 - (min_dist * 0.4)))
        
        # Actionable Survival Guidelines for Founders
        actionable_lessons = [
            {
                "rule": "1. Decouple User Retention from Token Emissions",
                "guidance": "Measure organic product engagement exclusively without farming multipliers. If retention drops >70% 30 days post-airdrop, pivot tokenomics immediately."
            },
            {
                "rule": "2. Maintain Positive Unit Economics (Rev / Infra > 1.2x)",
                "guidance": "L2 sequencers, RPC infrastructure, and oracle fees must not exceed 80% of net protocol gas fee capture to avoid bankruptcy traps."
            },
            {
                "rule": "3. Decentralize Cross-Chain & LP Dependencies",
                "guidance": "Ensure no single bridge, DEX pool, or market maker commands >40% of systemic liquidity to prevent single-point-of-failure contagion."
            }
        ]

        return {
            "closest_archetype": best_match["name"],
            "failure_pattern_match": best_match["archetype"],
            "lead_vector_match": best_match["lead_vector"],
            "similarity_score": f"{similarity_pct:.1f}%",
            "primary_case_lesson": best_match["survival_lesson"],
            "actionable_lessons": actionable_lessons
        }
