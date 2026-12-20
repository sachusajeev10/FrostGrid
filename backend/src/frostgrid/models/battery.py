"""Battery energy-storage system (BESS) state-of-charge and efficiency model."""

from dataclasses import dataclass

from frostgrid.core.constants import DT_HOURS, SOC_TOL
from frostgrid.schemas.festival import BatteryAsset


@dataclass(frozen=True)
class BatteryStepResult:
    """Single-step BESS operation outcome with explicit efficiency losses."""

    soc_start_fraction: float
    soc_end_fraction: float
    energy_start_kwh: float
    energy_end_kwh: float
    charge_kw: float
    discharge_kw: float
    loss_kw: float
    clamped_by_limit: bool


class BatteryModel:
    """Stateful single-step BESS physics helper keeping SOC within physical bounds.

    Equations:
        E(t)       = SOC(t) * C_usable
        P_ch,max   = min(P_ch_rated, (E_max - E(t)) / (eta_ch * dt))
        P_dis,max  = min(P_dis_rated, (E(t) - E_min) * eta_dis / dt)
        E(t+1)     = E(t) + (eta_ch * P_ch - P_dis / eta_dis) * dt
        P_loss     = (1 - eta_ch) * P_ch + (1 / eta_dis - 1) * P_dis
    """

    def __init__(self, spec: BatteryAsset, dt_hours: float = DT_HOURS) -> None:
        self.spec = spec
        self.dt_hours = dt_hours
        self.e_min_kwh = spec.soc_min_fraction * spec.usable_capacity_kwh
        self.e_max_kwh = spec.soc_max_fraction * spec.usable_capacity_kwh
        self._energy_kwh = spec.soc_init_fraction * spec.usable_capacity_kwh

    @property
    def energy_kwh(self) -> float:
        return self._energy_kwh

    @property
    def soc_fraction(self) -> float:
        return self._energy_kwh / self.spec.usable_capacity_kwh

    def max_charge_kw(self) -> float:
        """Maximum AC charging power (kW) allowed by both kW rating and SOC ceiling."""
        headroom_kwh = max(0.0, self.e_max_kwh - self._energy_kwh)
        energy_limited_kw = headroom_kwh / (self.spec.charge_efficiency * self.dt_hours)
        return min(self.spec.max_charge_kw, energy_limited_kw)

    def max_discharge_kw(self) -> float:
        """Maximum AC discharging power (kW) allowed by both kW rating and SOC floor."""
        available_kwh = max(0.0, self._energy_kwh - self.e_min_kwh)
        energy_limited_kw = (available_kwh * self.spec.discharge_efficiency) / self.dt_hours
        return min(self.spec.max_discharge_kw, energy_limited_kw)

    def step(self, charge_request_kw: float = 0.0, discharge_request_kw: float = 0.0) -> BatteryStepResult:
        """Execute one 15-minute charge or discharge transition (mutually exclusive).

        If both charge and discharge are requested simultaneously, net AC intent is
        resolved so the battery never charges and discharges in the same step.
        """
        if charge_request_kw < 0.0 or discharge_request_kw < 0.0:
            raise ValueError("Battery charge and discharge requests must be non-negative.")

        net_kw = charge_request_kw - discharge_request_kw
        energy_start = self._energy_kwh
        soc_start = energy_start / self.spec.usable_capacity_kwh
        clamped = False

        if net_kw > 0.0:
            cap = self.max_charge_kw()
            charge_kw = min(net_kw, cap)
            discharge_kw = 0.0
            if charge_kw < net_kw - 1e-12:
                clamped = True
        elif net_kw < 0.0:
            req_dis = -net_kw
            cap = self.max_discharge_kw()
            charge_kw = 0.0
            discharge_kw = min(req_dis, cap)
            if discharge_kw < req_dis - 1e-12:
                clamped = True
        else:
            charge_kw = 0.0
            discharge_kw = 0.0

        delta_e_kwh = (
            self.spec.charge_efficiency * charge_kw
            - discharge_kw / self.spec.discharge_efficiency
        ) * self.dt_hours
        energy_end = energy_start + delta_e_kwh

        # Guard against floating-point overshoot at exact SOC bounds
        if energy_end < self.e_min_kwh and energy_end >= self.e_min_kwh - SOC_TOL * self.spec.usable_capacity_kwh:
            energy_end = self.e_min_kwh
        if energy_end > self.e_max_kwh and energy_end <= self.e_max_kwh + SOC_TOL * self.spec.usable_capacity_kwh:
            energy_end = self.e_max_kwh

        if energy_end < self.e_min_kwh - 1e-6 or energy_end > self.e_max_kwh + 1e-6:
            raise ValueError(
                f"Battery energy {energy_end:.6f} kWh escaped bounds "
                f"[{self.e_min_kwh:.6f}, {self.e_max_kwh:.6f}] kWh."
            )

        loss_kw = (1.0 - self.spec.charge_efficiency) * charge_kw + (
            (1.0 / self.spec.discharge_efficiency) - 1.0
        ) * discharge_kw

        self._energy_kwh = energy_end
        soc_end = energy_end / self.spec.usable_capacity_kwh

        return BatteryStepResult(
            soc_start_fraction=soc_start,
            soc_end_fraction=soc_end,
            energy_start_kwh=energy_start,
            energy_end_kwh=energy_end,
            charge_kw=charge_kw,
            discharge_kw=discharge_kw,
            loss_kw=loss_kw,
            clamped_by_limit=clamped,
        )
