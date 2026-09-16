import unittest

from jarvis.evolution import (
    EvolutionNeedDetector,
    EvolutionNeedSource,
    EvolutionSignal,
    EvolutionTarget,
)


class EvolutionNeedsTests(unittest.TestCase):
    def test_signal_is_converted_to_an_inert_need(self) -> None:
        signal = EvolutionSignal(
            source=EvolutionNeedSource.OBSERVABILITY,
            description="Repeated latency threshold breaches were observed.",
            target=EvolutionTarget.ORCHESTRATION,
            evidence=("metric:latency_p95=2.4s", "threshold:2.0s"),
        )

        need = EvolutionNeedDetector().detect(
            signal,
            need_id="need-001",
            title="Review orchestration latency",
        )

        self.assertEqual(need.source, EvolutionNeedSource.OBSERVABILITY)
        self.assertEqual(need.target, EvolutionTarget.ORCHESTRATION)
        self.assertEqual(need.evidence, signal.evidence)
        self.assertFalse(hasattr(need, "operation"))

    def test_empty_signal_description_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            EvolutionSignal(
                source=EvolutionNeedSource.USER,
                description=" ",
                target=EvolutionTarget.AGENT,
                evidence=("request-42",),
            )

    def test_signal_requires_evidence(self) -> None:
        with self.assertRaises(ValueError):
            EvolutionSignal(
                source=EvolutionNeedSource.ANOMALY,
                description="An anomaly was detected.",
                target=EvolutionTarget.RESILIENCE,
            )

    def test_need_requires_identity_and_rationale(self) -> None:
        signal = EvolutionSignal(
            source=EvolutionNeedSource.CAPABILITY,
            description="A capability gap was explicitly reported.",
            target=EvolutionTarget.CAPABILITY,
            evidence=("capability-gap:browser-search",),
        )
        detector = EvolutionNeedDetector()

        with self.assertRaises(ValueError):
            detector.detect(signal, need_id=" ", title="Add search capability")

        with self.assertRaises(ValueError):
            detector.detect(signal, need_id="need-002", title=" ")


if __name__ == "__main__":
    unittest.main()
