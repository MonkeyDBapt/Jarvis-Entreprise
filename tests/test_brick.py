import unittest

from jarvis.core import SpecializedBrick


class SpecializedBrickModelTests(unittest.TestCase):
    def test_declares_identity_and_specialization(self) -> None:
        brick = SpecializedBrick(
            id="brick.browser",
            name="Browser Use",
            family="browser",
            description="Specialized web navigation brick.",
        )
        self.assertEqual(brick.id, "brick.browser")
        self.assertEqual(brick.name, "Browser Use")
        self.assertEqual(brick.family, "browser")
        self.assertEqual(brick.description, "Specialized web navigation brick.")

    def test_optional_metadata_defaults_to_empty(self) -> None:
        brick = SpecializedBrick(id="brick.test", name="Test", family="test")
        self.assertEqual(brick.source, "")
        self.assertEqual(brick.version, "")
        self.assertEqual(brick.capabilities, [])
        self.assertEqual(brick.requirements, {})
        self.assertEqual(brick.configuration, {})

    def test_metadata_is_declarative(self) -> None:
        brick = SpecializedBrick(
            id="brick.code",
            name="OpenHands SDK",
            family="code",
            source="github",
            version="test",
            capabilities=["code.read", "code.execute"],
            requirements={"python": ">=3.12"},
            configuration={"workspace": "isolated"},
        )
        self.assertEqual(brick.source, "github")
        self.assertEqual(brick.version, "test")
        self.assertEqual(brick.capabilities, ["code.read", "code.execute"])
        self.assertEqual(brick.requirements["python"], ">=3.12")
        self.assertEqual(brick.configuration["workspace"], "isolated")

    def test_instances_do_not_share_mutable_defaults(self) -> None:
        first = SpecializedBrick(id="brick.one", name="One", family="test")
        second = SpecializedBrick(id="brick.two", name="Two", family="test")
        first.capabilities.append("cap.test")
        first.configuration["mode"] = "safe"
        self.assertEqual(second.capabilities, [])
        self.assertEqual(second.configuration, {})


if __name__ == "__main__":
    unittest.main()
