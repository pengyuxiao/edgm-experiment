"""Standard LinUCB and bounded reward arithmetic for independent offline evaluation."""
import json
import math
from pathlib import Path
import random

from .linucb import SharedLinearModel, cholesky, finite, solve, vector
from .reward_history import atomic, canonical


class OfflineLinUCB:
    """Shared ridge model trained on the scalar reward of the selected context."""

    def __init__(self, dimension, *, alpha=1.0, seed=0):
        if not finite(alpha) or alpha < 0:
            raise ValueError("alpha must be finite and nonnegative")
        self.model = SharedLinearModel(dimension)
        self.alpha = alpha
        self.random = random.Random(seed)

    def choose(self, contexts):
        if not contexts:
            raise ValueError("at least one candidate context is required")
        lower = cholesky(self.model.A)
        theta = solve(lower, self.model.b)
        scores = {}
        for candidate, context in contexts.items():
            mean, deviation = self.model.score_context(context, lower, theta)
            scores[candidate] = mean + self.alpha * deviation
        best = max(scores.values())
        ties = [candidate for candidate, score in scores.items() if score == best]
        return ties[0] if len(ties) == 1 else self.random.choice(ties)

    def update(self, context, reward):
        if reward is not None:
            self.model.update(context, reward)

    def save(self, path):
        state = dict(schema="offline-linucb-v1", alpha=self.alpha,
                     dimension=self.model.dimension, rng=self.random.getstate(),
                     **self.model.snapshot())
        atomic(path, canonical(state) + b"\n")

    @classmethod
    def load(cls, path):
        state = json.loads(Path(path).read_text())
        if state["schema"] != "offline-linucb-v1":
            raise ValueError("unrecognized LinUCB state")
        learner = cls(state["dimension"], alpha=state["alpha"])
        matrix = [vector(row, learner.model.dimension) for row in state["A"]]
        if len(matrix) != learner.model.dimension:
            raise ValueError("invalid checkpoint dimension")
        cholesky(matrix)
        count = state["model_update_count"]
        if type(count) is not int or count < 0:
            raise ValueError("invalid checkpoint update count")
        version, generator, cached_gaussian = state["rng"]
        learner.random.setstate((version, tuple(generator), cached_gaussian))
        learner.model.A = matrix
        learner.model.b = vector(state["b"], learner.model.dimension)
        learner.model.update_count = count
        return learner


def reward_components(status, *, parse_ok, prior_visits, agreeing, observations,
                      defect_id=None, seen_defects=(), weights=(0.60, 0.25, 0.15)):
    """Compute D/N/E for labeled offline data. The caller owns independent defect IDs."""
    if type(parse_ok) is not bool:
        raise ValueError("parse_ok must be boolean")
    if any(type(value) is not int or value < 0
           for value in (prior_visits, agreeing, observations)) or agreeing > observations:
        raise ValueError("invalid evidence counts")
    if len(weights) != 3 or any(not finite(w) or w < 0 for w in weights) or not math.isclose(sum(weights), 1):
        raise ValueError("reward weights must be nonnegative and sum to one")
    if status not in {"MATCH", "CONFIRMED_DEFECT", "MISMATCH", "UNKNOWN"}:
        raise ValueError("unrecognized diagnostic outcome")
    if not parse_ok or status in {"UNKNOWN", "MISMATCH"} or agreeing == 0:
        reason = ("PARSE_FAILURE" if not parse_ok else
                  status if status in {"UNKNOWN", "MISMATCH"} else "NO_AGREEING_OBSERVATION")
        return dict(D=None, N=None, E=None, reward=None, reason=reason)
    if status == "CONFIRMED_DEFECT" and (not isinstance(defect_id, str) or not defect_id.strip()):
        raise ValueError("confirmation requires an independently assigned defect identity")
    diagnostic = float(status == "CONFIRMED_DEFECT" and defect_id not in seen_defects)
    novelty = 1 / math.sqrt(1 + prior_visits)
    reliability = (agreeing / observations) * min(observations / 3, 1)
    total = math.fsum(w * score for w, score in zip(weights, (diagnostic, novelty, reliability)))
    return dict(D=diagnostic, N=novelty, E=reliability, reward=total, reason=None)
