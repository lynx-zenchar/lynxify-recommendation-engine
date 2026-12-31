"""Choose a CPU budget from host metrics. All memory thresholds use GiB."""

from dataclasses import dataclass


def budget(metrics, swap_rate=0, *, loaded=True):
    # A fresh model can consume another ~0.8 GiB before the next sample.
    free = metrics["available"] - (0 if loaded else 0.8)
    if (
        free < 2.5
        or metrics["mem_psi"] >= 1
        or metrics["cpu"] >= 35
        or metrics["io"] >= 20
        or swap_rate > 1024
    ):
        return 0
    if free < 4 or metrics["cpu"] >= 15 or metrics["io"] >= 10:
        return 1
    if free > 8 and metrics["cpu"] < 5 and metrics["io"] < 5:
        return 8
    return 2 if free <= 6 else 4


@dataclass
class Governor:
    current: int = 0
    stable_since: float | None = None

    def update(self, target, now):
        if target <= self.current:
            self.current = target
            self.stable_since = None
        elif self.stable_since is None:
            self.stable_since = now
        elif now - self.stable_since >= 60:
            self.current = min(target, max(1, self.current * 2))
            self.stable_since = now
        return self.current
