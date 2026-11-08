"""Central registry for process-scoped JARVIS services.

Registration is descriptive and never starts a service. Initialization and
shutdown are explicit operations; externally managed services are observed,
not launched or terminated by this registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from threading import RLock
from typing import Any, Callable, Mapping


class ServiceStatus(str, Enum):
    """Lifecycle states exposed by the central service registry."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    ERROR = "error"
    STOPPED = "stopped"
    INITIALIZING = "initializing"


class ServiceRegistryError(RuntimeError):
    """Base error raised by service registry operations."""


class ServiceDependencyError(ServiceRegistryError):
    """Raised when a service dependency is missing, unhealthy, or active."""


class ServiceInitializationError(ServiceRegistryError):
    """Raised when a service factory fails."""


class ServiceShutdownError(ServiceRegistryError):
    """Raised when a service shutdown callback fails."""


HealthCheck = Callable[[Any], bool | Mapping[str, object]]
ServiceFactory = Callable[[], Any]
ServiceStopper = Callable[[Any], None]


@dataclass(frozen=True, slots=True)
class ServiceSnapshot:
    """Safe, immutable view of one registered service."""

    service_id: str
    status: ServiceStatus
    dependencies: tuple[str, ...] = ()
    managed_externally: bool = False
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.service_id,
            "status": self.status.value,
            "dependencies": list(self.dependencies),
            "managed_externally": self.managed_externally,
            "error": self.error,
        }


@dataclass(slots=True)
class _ServiceRecord:
    service_id: str
    instance: Any = None
    factory: ServiceFactory | None = None
    dependencies: tuple[str, ...] = ()
    health_check: HealthCheck | None = None
    stopper: ServiceStopper | None = None
    managed_externally: bool = False
    status: ServiceStatus = ServiceStatus.STOPPED
    error: str | None = None


class ServiceRegistry:
    """Thread-safe registry for discovering and managing existing services.

    Services with factories remain stopped until initialize() is called.
    Dependencies are validated but never started implicitly.
    """

    def __init__(self) -> None:
        self._services: dict[str, _ServiceRecord] = {}
        self._lock = RLock()

    def register(
        self,
        service_id: str,
        *,
        instance: Any = None,
        factory: ServiceFactory | None = None,
        dependencies: tuple[str, ...] | list[str] = (),
        health_check: HealthCheck | None = None,
        stopper: ServiceStopper | None = None,
        managed_externally: bool = False,
        initial_status: ServiceStatus | None = None,
    ) -> ServiceSnapshot:
        """Register an existing instance or an explicitly initialized factory."""
        if not isinstance(service_id, str) or not service_id.strip():
            raise ValueError("service_id must be a non-empty string")
        if (instance is None) == (factory is None):
            raise ValueError("provide exactly one of instance or factory")
        normalized_id = service_id.strip()
        normalized_dependencies = tuple(dict.fromkeys(dependencies))
        if any(not isinstance(item, str) or not item.strip() for item in normalized_dependencies):
            raise ValueError("dependencies must contain non-empty service identifiers")
        if normalized_id in normalized_dependencies:
            raise ServiceDependencyError(f"service cannot depend on itself: {normalized_id}")
        if managed_externally and factory is not None:
            raise ValueError("externally managed services cannot have registry factories")

        status = initial_status
        if status is None:
            status = ServiceStatus.AVAILABLE if instance is not None else ServiceStatus.STOPPED
        if instance is None and status is ServiceStatus.AVAILABLE:
            raise ValueError("a service without an instance cannot start as available")

        with self._lock:
            if normalized_id in self._services:
                raise ServiceRegistryError(f"service already registered: {normalized_id}")
            record = _ServiceRecord(
                service_id=normalized_id,
                instance=instance,
                factory=factory,
                dependencies=normalized_dependencies,
                health_check=health_check,
                stopper=stopper,
                managed_externally=managed_externally,
                status=status,
            )
            self._services[normalized_id] = record
            return self._snapshot(record)

    def discover(self) -> tuple[ServiceSnapshot, ...]:
        """Return a stable, sorted snapshot of all registered services."""
        with self._lock:
            return tuple(self._snapshot(self._services[key]) for key in sorted(self._services))

    def get(self, service_id: str) -> Any:
        """Return an available instance; never initialize it as a side effect."""
        with self._lock:
            record = self._require(service_id)
            if record.status is not ServiceStatus.AVAILABLE or record.instance is None:
                raise ServiceRegistryError(
                    f"service is not available: {record.service_id} ({record.status.value})"
                )
            return record.instance

    def status(self, service_id: str) -> ServiceSnapshot:
        with self._lock:
            return self._snapshot(self._require(service_id))

    def initialize(self, service_id: str) -> Any:
        """Initialize one explicitly requested service after checking dependencies.

        Dependencies must already be available. The registry never starts them
        automatically, even when the requested service depends on them.
        """
        with self._lock:
            record = self._require(service_id)
            if record.status is ServiceStatus.AVAILABLE and record.instance is not None:
                return record.instance
            if record.managed_externally:
                raise ServiceRegistryError(
                    f"service is managed externally and cannot be initialized here: {record.service_id}"
                )
            if record.factory is None:
                raise ServiceRegistryError(f"service has no initializer: {record.service_id}")
            if record.status is ServiceStatus.INITIALIZING:
                raise ServiceDependencyError(f"cyclic initialization detected: {record.service_id}")

            self._validate_dependency_graph(record.service_id)
            for dependency_id in record.dependencies:
                dependency = self._require(dependency_id)
                if dependency.status is not ServiceStatus.AVAILABLE or dependency.instance is None:
                    raise ServiceDependencyError(
                        f"dependency is not available: {record.service_id} requires {dependency_id}"
                    )

            record.status = ServiceStatus.INITIALIZING
            record.error = None
            try:
                instance = record.factory()
                if instance is None:
                    raise RuntimeError("service factory returned no instance")
            except Exception as exc:
                record.instance = None
                record.status = ServiceStatus.ERROR
                record.error = type(exc).__name__
                raise ServiceInitializationError(
                    f"failed to initialize service {record.service_id}: {type(exc).__name__}"
                ) from exc

            record.instance = instance
            record.status = ServiceStatus.AVAILABLE
            return instance

    def check_health(self, service_id: str) -> ServiceSnapshot:
        """Run a registered health probe and update availability without starting anything."""
        with self._lock:
            record = self._require(service_id)
            if record.status is ServiceStatus.STOPPED:
                return self._snapshot(record)
            if record.instance is None:
                record.status = ServiceStatus.UNAVAILABLE
                return self._snapshot(record)
            if record.health_check is None:
                return self._snapshot(record)
            try:
                result = record.health_check(record.instance)
                healthy = result if isinstance(result, bool) else result.get("healthy") is True
                record.status = ServiceStatus.AVAILABLE if healthy else ServiceStatus.UNAVAILABLE
                record.error = None
            except Exception as exc:
                record.status = ServiceStatus.ERROR
                record.error = type(exc).__name__
            return self._snapshot(record)

    def check_all_health(self) -> tuple[ServiceSnapshot, ...]:
        """Check all registered services; probes never start or restart services."""
        with self._lock:
            service_ids = tuple(sorted(self._services))
        return tuple(self.check_health(service_id) for service_id in service_ids)

    def stop(self, service_id: str) -> ServiceSnapshot:
        """Stop one service only when no available service depends on it."""
        with self._lock:
            record = self._require(service_id)
            active_dependents = [
                item.service_id
                for item in self._services.values()
                if record.service_id in item.dependencies
                and item.status in {ServiceStatus.AVAILABLE, ServiceStatus.INITIALIZING}
            ]
            if active_dependents:
                raise ServiceDependencyError(
                    f"cannot stop {record.service_id}; active dependents: {', '.join(sorted(active_dependents))}"
                )
            if record.status is ServiceStatus.STOPPED:
                return self._snapshot(record)
            if record.instance is not None and record.stopper is not None:
                try:
                    record.stopper(record.instance)
                except Exception as exc:
                    record.status = ServiceStatus.ERROR
                    record.error = type(exc).__name__
                    raise ServiceShutdownError(
                        f"failed to stop service {record.service_id}: {type(exc).__name__}"
                    ) from exc
            record.instance = None
            record.status = ServiceStatus.STOPPED
            record.error = None
            return self._snapshot(record)

    def stop_all(self) -> tuple[ServiceSnapshot, ...]:
        """Stop services in reverse dependency order; continue after individual failures."""
        with self._lock:
            order = self._dependency_order()
        errors: list[Exception] = []
        for service_id in reversed(order):
            try:
                self.stop(service_id)
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise ServiceShutdownError(
                f"{len(errors)} service(s) failed to stop: {', '.join(type(error).__name__ for error in errors)}"
            ) from errors[0]
        return self.discover()

    def _validate_dependency_graph(self, service_id: str) -> None:
        self._dependency_order(service_id)

    def _dependency_order(self, root: str | None = None) -> tuple[str, ...]:
        visited: set[str] = set()
        visiting: set[str] = set()
        ordered: list[str] = []

        def visit(current: str) -> None:
            if current in visiting:
                raise ServiceDependencyError(f"cyclic service dependency detected: {current}")
            if current in visited:
                return
            record = self._require(current)
            visiting.add(current)
            for dependency_id in record.dependencies:
                visit(dependency_id)
            visiting.remove(current)
            visited.add(current)
            ordered.append(current)

        targets = (root,) if root is not None else tuple(sorted(self._services))
        for target in targets:
            visit(target)
        return tuple(ordered)

    def _require(self, service_id: str) -> _ServiceRecord:
        try:
            return self._services[service_id]
        except KeyError as exc:
            raise ServiceRegistryError(f"unknown service: {service_id}") from exc

    @staticmethod
    def _snapshot(record: _ServiceRecord) -> ServiceSnapshot:
        return ServiceSnapshot(
            service_id=record.service_id,
            status=record.status,
            dependencies=record.dependencies,
            managed_externally=record.managed_externally,
            error=record.error,
        )


__all__ = [
    "ServiceDependencyError",
    "ServiceInitializationError",
    "ServiceRegistry",
    "ServiceRegistryError",
    "ServiceShutdownError",
    "ServiceSnapshot",
    "ServiceStatus",
]
