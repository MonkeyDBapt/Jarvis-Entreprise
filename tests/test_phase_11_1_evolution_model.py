import unittest

from jarvis.evolution import EvolutionChange, EvolutionProposal, EvolutionStatus, EvolutionTarget


class EvolutionModelTests(unittest.TestCase):
    def test_proposal_describes_change_without_applying_it(self) -> None:
        change = EvolutionChange(
            target=EvolutionTarget.AGENT,
            operation="update_configuration",
            identifier="research-agent",
            reason="Improve retrieval configuration",
            before={"limit": 5},
            after={"limit": 10},
        )
        proposal = EvolutionProposal(
            id="evo-001",
            title="Improve research agent",
            changes=(change,),
            rationale="Increase retrieval capacity.",
        )

        self.assertEqual(proposal.status, EvolutionStatus.PROPOSED)
        self.assertEqual(proposal.targets, frozenset({EvolutionTarget.AGENT}))
        self.assertEqual(change.before, {"limit": 5})
        self.assertEqual(change.after, {"limit": 10})

    def test_empty_operation_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            EvolutionChange(
                target=EvolutionTarget.AGENT,
                operation=" ",
                identifier="agent-1",
            )

    def test_empty_proposal_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            EvolutionProposal(id="evo-002", title="No changes")


if __name__ == "__main__":
    unittest.main()
