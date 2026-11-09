from __future__ import annotations

import unittest

from jarvis.runtime.registry import (
    ServiceDependencyError,
    ServiceInitializationError,
    ServiceRegistry,
    ServiceRegistryError,
    ServiceStatus,
)


class ServiceRegistryTests(unittest.TestCase):
    def test_register_and_discover_existing_services_without_starting_factories(self) -> None:
        registry = ServiceRegistry()
        created = []
        registry.register("existing", instance=object())
        registry.register("optional", factory=lambda: created.append("started") or object())

        snapshots = {item.service_id: item for item in registry.discover()}
        self.assertEqual(snapshots["existing"].status, ServiceStatus.AVAILABLE)
        self.assertEqual(snapshots["optional"].status, ServiceStatus.STOPPED)
        self.assertEqual(created, [])
        with self.assertRaises(ServiceRegistryError):
            registry.get("optional")

    def test_initialize_requires_dependencies_to_be_available_and_never_starts_them(self) -> None:
        registry = ServiceRegistry()
        calls = []
        registry.register("dependency", factory=lambda: calls.append("dependency") or object())
        registry.register(
            "consumer",
            factory=lambda: calls.append("consumer") or object(),
            dependencies=("dependency",),
        )

        with self.assertRaises(ServiceDependencyError):
            registry.initialize("consumer")
        self.assertEqual(calls, [])

        registry.initialize("dependency")
        registry.initialize("consumer")
        self.assertEqual(calls, ["dependency", "consumer"])

    def test_missing_dependency_is_reported(self) -> None:
        registry = ServiceRegistry()
        registry.register("consumer", factory=object, dependencies=("missing",))
        with self.assertRaises(ServiceRegistryError):
            registry.initialize("consumer")

    def test_transitive_dependencies_must_also_be_available(self) -> None:
        registry = ServiceRegistry()
        registry.register("root", instance=object(), initial_status=ServiceStatus.UNAVAILABLE)
        registry.register("middle", instance=object(), dependencies=("root",))
        registry.register("top", factory=object, dependencies=("middle",))
        with self.assertRaises(ServiceDependencyError):
            registry.initialize("top")

    def test_dependency_cycles_are_rejected(self) -> None:
        registry = ServiceRegistry()
        registry.register("first", factory=object, dependencies=("second",))
        registry.register("second", factory=object, dependencies=("first",))
        with self.assertRaises(ServiceDependencyError):
            registry.initialize("first")

    def test_factory_failure_sets_error_state_and_can_be_retried(self) -> None:
        registry = ServiceRegistry()
        attempts = 0

        def factory():
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise OSError("private detail")
            return object()

        registry.register("flaky", factory=factory)
        with self.assertRaises(ServiceInitializationError):
            registry.initialize("flaky")
        failed = registry.status("flaky")
        self.assertEqual(failed.status, ServiceStatus.ERROR)
        self.assertEqual(failed.error, "OSError")
        self.assertNotIn("private detail", str(failed.as_dict()))

        registry.initialize("flaky")
        self.assertEqual(registry.status("flaky").status, ServiceStatus.AVAILABLE)

    def test_health_check_reports_unavailable_and_error_without_restarting(self) -> None:
        registry = ServiceRegistry()
        registry.register("external", instance=object(), health_check=lambda _: False)
        registry.register(
            "broken",
            instance=object(),
            health_check=lambda _: (_ for _ in ()).throw(TimeoutError()),
        )
        snapshots = {item.service_id: item for item in registry.check_all_health()}
        self.assertEqual(snapshots["external"].status, ServiceStatus.UNAVAILABLE)
        self.assertEqual(snapshots["broken"].status, ServiceStatus.ERROR)
        self.assertEqual(snapshots["broken"].error, "TimeoutError")

    def test_external_service_is_observed_but_not_initialized_by_registry(self) -> None:
        registry = ServiceRegistry()
        registry.register(
            "hermes",
            instance=object(),
            managed_externally=True,
            initial_status=ServiceStatus.UNAVAILABLE,
        )
        with self.assertRaises(ServiceRegistryError):
            registry.initialize("hermes")
        stopped = registry.stop("hermes")
        self.assertEqual(stopped.status, ServiceStatus.STOPPED)

    def test_stop_refuses_active_dependents_and_stop_all_uses_reverse_order(self) -> None:
        registry = ServiceRegistry()
        stopped = []
        registry.register("base", instance=object(), stopper=lambda _: stopped.append("base"))
        registry.register(
            "consumer",
            instance=object(),
            dependencies=("base",),
            stopper=lambda _: stopped.append("consumer"),
        )
        with self.assertRaises(ServiceDependencyError):
            registry.stop("base")

        registry.stop_all()
        self.assertEqual(stopped, ["consumer", "base"])
        self.assertEqual(
            {item.service_id: item.status for item in registry.discover()},
            {"base": ServiceStatus.STOPPED, "consumer": ServiceStatus.STOPPED},
        )

    def test_duplicate_registration_and_invalid_instance_factory_pair_are_rejected(self) -> None:
        registry = ServiceRegistry()
        registry.register("one", instance=object())
        with self.assertRaises(ServiceRegistryError):
            registry.register("one", instance=object())
        with self.assertRaises(ValueError):
            registry.register("invalid")


if __name__ == "__main__":
    unittest.main()
