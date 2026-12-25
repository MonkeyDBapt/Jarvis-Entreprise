"""Provider-neutral model selection and routing for JARVIS intelligence."""

from __future__ import annotations

from dataclasses import dataclass

from .control import ModelControlConstraints
from .model import Model, ModelCapability, ModelType
from .registry import ModelRegistry


@dataclass(frozen=True)
class ModelSelectionRequest:
    """Declarative constraints used to select an available model."""

    model_id: str | None = None
    model_type: ModelType | None = None
    required_capabilities: tuple[ModelCapability, ...] = ()
    provider: str | None = None
    excluded_model_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.model_id is not None and not self.model_id.strip():
            raise ValueError("L'identifiant de modèle préféré ne peut pas être vide.")
        if self.provider is not None and not self.provider.strip():
            raise ValueError("Le fournisseur préféré ne peut pas être vide.")
        if len(set(self.required_capabilities)) != len(self.required_capabilities):
            raise ValueError("Les capacités requises ne peuvent pas être dupliquées.")
        if len(set(self.excluded_model_ids)) != len(self.excluded_model_ids):
            raise ValueError("Les modèles exclus ne peuvent pas être dupliqués.")

    @property
    def has_exclusions(self) -> bool:
        return bool(self.excluded_model_ids)


@dataclass(frozen=True)
class ModelSelectionResult:
    """Deterministic result of a model selection operation."""

    model: Model
    reason: str


class ModelRouter:
    """Select a registered model from declarative routing and hard controls."""

    def __init__(self, registry: ModelRegistry) -> None:
        self._registry = registry

    def select(
        self,
        request: ModelSelectionRequest,
        controls: ModelControlConstraints | None = None,
    ) -> ModelSelectionResult:
        """Select the first non-excluded model satisfying routing and controls.

        An online model is never picked by itself while the registry holds another one:
        messages leave the local network only when the owner chooses that model.
        """
        if controls is not None:
            controls.validate_selection(request)

        if request.model_id is not None:
            model = self._registry.get(request.model_id)
            self._ensure_matches(model, request)
            self._ensure_not_excluded(model, request)
            if controls is not None:
                controls.validate(model)
            return ModelSelectionResult(model=model, reason="explicit_model_id")

        models = self._registry.list()
        offline = [model for model in models if not model.online]
        candidates = [
            model
            for model in offline or models
            if self._matches(model, request) and not self._is_excluded(model, request)
        ]
        if controls is not None:
            candidates = [model for model in candidates if self._satisfies_controls(model, controls)]

        if not candidates:
            hint = (
                " Vous pouvez choisir vous-même un modèle en ligne dans la liste."
                if offline and len(offline) < len(models) else ""
            )
            raise LookupError("Aucun modèle enregistré ne satisfait les contraintes de sélection." + hint)

        reason = "fallback_constraint_match" if request.has_exclusions else "constraint_match"
        return ModelSelectionResult(model=candidates[0], reason=reason)

    @staticmethod
    def _matches(model: Model, request: ModelSelectionRequest) -> bool:
        if request.model_type is not None and model.model_type is not request.model_type:
            return False
        if request.provider is not None and model.provider != request.provider:
            return False
        return all(model.supports(capability) for capability in request.required_capabilities)

    @staticmethod
    def _is_excluded(model: Model, request: ModelSelectionRequest) -> bool:
        return model.id in request.excluded_model_ids or model.model_id in request.excluded_model_ids

    @classmethod
    def _ensure_not_excluded(cls, model: Model, request: ModelSelectionRequest) -> None:
        if cls._is_excluded(model, request):
            raise LookupError(f"Le modèle '{model.id}' est temporairement exclu après un échec.")

    @staticmethod
    def _satisfies_controls(model: Model, controls: ModelControlConstraints) -> bool:
        try:
            controls.validate(model)
        except LookupError:
            return False
        return True

    @classmethod
    def _ensure_matches(cls, model: Model, request: ModelSelectionRequest) -> None:
        if not cls._matches(model, request):
            raise LookupError(
                f"Le modèle '{model.id}' ne satisfait pas les contraintes de sélection."
            )


__all__ = ["ModelRouter", "ModelSelectionRequest", "ModelSelectionResult"]
