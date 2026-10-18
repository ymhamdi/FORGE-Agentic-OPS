"""Toy physics for lab 0.1: a hot-water tank cooling toward ambient (lumped capacitance).

    T(t) = T_amb + (T0 - T_amb) * exp(-t / tau),   tau = m * c_p / UA

One thermal node, no heat input, no stratification. Illustrative constants, not a real tank.
"""

import math

T0_C = 85.0  # initial water temperature, degC
T_AMB_C = 20.0  # ambient temperature, degC
MASS_KG = 500.0  # ~500 L of water
CP_J_PER_KG_K = 4186.0  # specific heat of water
UA_W_PER_K = 50.0  # overall heat-loss coefficient times area
TAU_S = MASS_KG * CP_J_PER_KG_K / UA_W_PER_K  # time constant, ~11.6 h


def tank_temperature(t_s: float) -> float:
    """Water temperature in degC after t_s seconds of cooling."""
    if t_s < 0:
        raise ValueError(f"t_s must be >= 0 seconds, got {t_s}")
    return T_AMB_C + (T0_C - T_AMB_C) * math.exp(-t_s / TAU_S)
