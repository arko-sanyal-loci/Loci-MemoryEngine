"""
loci_engine.trading
===================
Paper-only simulation layer integrating TRS v3.2 thermal schema,
CARD Router, Multi-Hop Deductive Stream Tie-Breaker, Garena Pacing,
and Economic ANOVA into an autonomous trading memory simulator.

EXECUTION_MODE = 'paper_only' — strict observation boundary.
No live market orders are placed or implied.
"""

from .entropy_trading import (
    LociTradingMemory,
    StreamPace,
    classify_tier,
    dequantize_heat,
    garena_pace,
    one_way_anova,
    pearson_r,
    quantize_heat,
    score_factor_combination,
)

__all__ = [
    "LociTradingMemory",
    "StreamPace",
    "classify_tier",
    "dequantize_heat",
    "garena_pace",
    "one_way_anova",
    "pearson_r",
    "quantize_heat",
    "score_factor_combination",
]
