import unittest

from jarvis.core import SpecializedBrick, SpecializedBrickRegistry


class SpecializedBrickRegistryTests(unittest.TestCase):
    def test_register_and_get_brick(self) -> None:
        registry = SpecializedBrickRegistry()
        brick = SpecializedBrick("b01", "Web", "web")

        registry.register(brick)

        self.assertIs(registry.get("b01"), brick)
        self.assertTrue(registry.contains("b01"))
        self.assertEqual(len(registry), 1)

    def test_duplicate_brick_ids_are_rejected(self) -> None:
        registry = SpecializedBrickRegistry()
        registry.register(SpecializedBrick("b01", "Web", "web"))

        with self.assertRaises(ValueError):
            registry.register(SpecializedBrick("b01", "Autre Web", "web"))

    def test_list_bricks_preserves_registration_order(self) -> None:
        registry = SpecializedBrickRegistry()
        first = SpecializedBrick("b01", "Web", "web")
        second = SpecializedBrick("b02", "Browser", "browser")

        registry.register(first)
        registry.register(second)

        self.assertEqual(registry.list_bricks(), [first, second])

    def test_unregister_removes_and_returns_brick(self) -> None:
        registry = SpecializedBrickRegistry()
        brick = SpecializedBrick("b01", "Web", "web")
        registry.register(brick)

        removed = registry.unregister("b01")

        self.assertIs(removed, brick)
        self.assertFalse(registry.contains("b01"))
        self.assertEqual(len(registry), 0)

    def test_unknown_brick_raises_key_error(self) -> None:
        registry = SpecializedBrickRegistry()

        with self.assertRaises(KeyError):
            registry.get("unknown")

        with self.assertRaises(KeyError):
            registry.unregister("unknown")


if __name__ == "__main__":
    unittest.main()
