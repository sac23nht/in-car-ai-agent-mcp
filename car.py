"""Simulated car: state, actions and safety rules. No real vehicle is involved."""
import time

CONFIRM_SECONDS = 60


class Car:
    def __init__(self):
        self.locked = True
        self.windows_open = False
        self.driving = False
        self.climate_on = False
        self.target_temp = 21.0
        self.cabin_temp = 8.0
        self.battery = 62
        self.charging = False
        self.charge_limit = 80
        self.tyre_pressure = {"front_left": 2.4, "front_right": 2.4,
                              "rear_left": 2.1, "rear_right": 2.4}
        self.unlock_requested_at = None
        self.log = []

    def _record(self, action, result):
        self.log = (self.log + [{"time": time.strftime("%H:%M:%S"), "action": action,
                                 "result": result}])[-50:]
        return result

    def unlock_pending(self):
        return (self.unlock_requested_at is not None
                and time.time() - self.unlock_requested_at < CONFIRM_SECONDS)

    def status(self):
        return {
            "locked": self.locked,
            "windows_open": self.windows_open,
            "climate_on": self.climate_on,
            "cabin_temp_c": self.cabin_temp,
            "target_temp_c": self.target_temp,
            "battery_percent": self.battery,
            "charging": self.charging,
            "charge_limit_percent": self.charge_limit,
            "unlock_waiting_for_confirmation": self.unlock_pending(),
        }

    def lock(self):
        self.unlock_requested_at = None
        if self.windows_open:
            return self._record("lock", "Refused: close the windows first.")
        self.locked = True
        return self._record("lock", "Doors locked.")

    def request_unlock(self):
        """Only asks. The doors stay locked until the user confirms."""
        if self.driving:
            return self._record("request_unlock", "Refused: the car is driving.")
        self.unlock_requested_at = time.time()
        return self._record("request_unlock",
                            "Not unlocked yet. The user must press Confirm unlock.")

    def confirm_unlock(self):
        """Called by the Confirm button only. It is deliberately not an MCP tool."""
        if not self.unlock_pending() or self.driving:
            return self._record("confirm_unlock", "Nothing to confirm, or it expired.")
        self.unlock_requested_at = None
        self.locked = False
        return self._record("confirm_unlock", "Doors unlocked.")

    def deny_unlock(self):
        """Called by the Deny button only."""
        if not self.unlock_pending():
            return self._record("deny_unlock", "Nothing to deny, or it expired.")
        self.unlock_requested_at = None
        return self._record("deny_unlock", "Unlock denied. The doors stay locked.")

    def set_climate(self, on, temperature=None):
        if temperature is not None:
            if not 16 <= temperature <= 28:
                return self._record("set_climate", "Refused: use 16 to 28 degrees C.")
            self.target_temp = temperature
        self.climate_on = on
        state = f"on, target {self.target_temp} C" if on else "off"
        return self._record("set_climate", f"Climate {state}.")

    def set_windows(self, open_windows):
        if open_windows and self.locked:
            return self._record("set_windows",
                                "Refused: windows cannot open while the car is locked.")
        self.windows_open = open_windows
        return self._record("set_windows",
                            "Windows opened." if open_windows else "Windows closed.")

    def set_charging(self, on, limit_percent=None):
        if limit_percent is not None:
            if not 50 <= limit_percent <= 100:
                return self._record("set_charging", "Refused: limit must be 50 to 100.")
            self.charge_limit = limit_percent
        if on and self.battery >= self.charge_limit:
            self.charging = False
            return self._record("set_charging", "Battery already at the charge limit.")
        self.charging = on
        state = f"started, limit {self.charge_limit}%" if on else "stopped"
        return self._record("set_charging", f"Charging {state}.")

    def health_check(self):
        low = [name for name, bar in self.tyre_pressure.items() if bar < 2.2]
        warnings = [f"Low tyre pressure: {name}" for name in low]
        if self.battery < 20:
            warnings.append("Low battery")
        return {"tyre_pressure_bar": self.tyre_pressure, "warnings": warnings}
