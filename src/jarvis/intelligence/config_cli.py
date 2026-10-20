"""Interactive CLI for declaring models already configured in Hermes."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .config_loader import load_model_registry, model_config_path
from .model import ModelCapability, ModelType


_CAPABILITY_CHOICES = tuple(ModelCapability)
_MODEL_TYPE_CHOICES = tuple(ModelType)


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", normalized.casefold()).strip("-") or "model"


def _choose_model_type(input_fn: Callable[[str], str]) -> ModelType:
    print("Type de modèle :")
    for index, model_type in enumerate(_MODEL_TYPE_CHOICES, start=1):
        print(f"  {index}. {model_type.value}")
    while True:
        answer = input_fn("Choix [1] : ").strip() or "1"
        if answer.isdigit() and 1 <= int(answer) <= len(_MODEL_TYPE_CHOICES):
            return _MODEL_TYPE_CHOICES[int(answer) - 1]
        print("Choix invalide. Indique un numéro de la liste.")


def _choose_capabilities(
    input_fn: Callable[[str], str], *, require_text_generation: bool = True
) -> tuple[ModelCapability, ...]:
    print("Capacités réellement prises en charge par ce modèle :")
    for index, capability in enumerate(_CAPABILITY_CHOICES, start=1):
        print(f"  {index}. {capability.value}")
    if require_text_generation:
        print("La génération de texte est obligatoire pour apparaître dans le sélecteur Web.")
    while True:
        answer = input_fn("Numéros séparés par des virgules [1] : ").strip() or "1"
        try:
            indexes = [int(value.strip()) for value in answer.split(",")]
            if not indexes or any(index < 1 or index > len(_CAPABILITY_CHOICES) for index in indexes):
                raise ValueError
            capabilities = tuple(dict.fromkeys(_CAPABILITY_CHOICES[index - 1] for index in indexes))
            if require_text_generation and ModelCapability.TEXT_GENERATION not in capabilities:
                print("Ajoute text_generation pour un modèle utilisable dans le chat.")
                continue
            return capabilities
        except ValueError:
            print("Liste invalide. Utilise les numéros affichés, séparés par des virgules.")


def _write_config(path: Path, document: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        prefix=path.name + ".",
        suffix=".tmp",
        dir=path.parent,
        delete=False,
    )
    temporary_path = Path(handle.name)
    try:
        with handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        load_model_registry(temporary_path)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def discover_ollama(
    path: Path,
    endpoint: str = "http://127.0.0.1:11434",
    timeout: float = 3.0,
) -> int:
    """Discover locally available Ollama models without downloading or overwriting any model."""
    try:
        parsed = urlsplit(endpoint.strip())
        _ = parsed.port  # Validate malformed/out-of-range ports before making a request.
    except ValueError as exc:
        print(f"URL Ollama invalide : {exc}", file=sys.stderr)
        return 1
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        print(
            "URL Ollama invalide : utilise une URL HTTP(S) sans identifiants, paramètres ni fragment.",
            file=sys.stderr,
        )
        return 1

    normalized_endpoint = endpoint.strip().rstrip("/")
    request = Request(
        normalized_endpoint + "/api/tags",
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, TimeoutError, ValueError, UnicodeDecodeError) as exc:
        print(f"Découverte Ollama impossible ({normalized_endpoint}) : {exc}", file=sys.stderr)
        return 1

    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        print("Réponse Ollama invalide : la liste 'models' est absente.", file=sys.stderr)
        return 1

    if path.exists():
        try:
            load_model_registry(path)
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f"Registre existant invalide ; aucune modification effectuée : {exc}", file=sys.stderr)
            return 1
    else:
        document = {"version": 1, "models": []}

    entries = document.get("models")
    if not isinstance(entries, list):
        print("Le registre doit contenir une liste 'models'.", file=sys.stderr)
        return 1

    existing_ids = {
        item.get("id")
        for item in entries
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    existing_pairs = {
        (item.get("provider"), item.get("model_id"))
        for item in entries
        if isinstance(item, dict)
    }
    discovered: list[dict[str, object]] = []
    for item in payload["models"]:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()
        stable_id = "ollama-" + _slug(name)
        if ("ollama", name) in existing_pairs:
            continue
        if stable_id in existing_ids:
            print(
                f"Identifiant '{stable_id}' déjà utilisé ; le modèle Ollama '{name}' est ignoré.",
                file=sys.stderr,
            )
            continue
        if any(candidate["id"] == stable_id for candidate in discovered):
            print(f"Identifiant ambigu ignoré pour le modèle Ollama '{name}'.", file=sys.stderr)
            continue
        discovered.append({
            "id": stable_id,
            "name": name,
            "provider": "ollama",
            "model_id": name,
            "model_type": ModelType.LLM.value,
            "capabilities": [ModelCapability.TEXT_GENERATION.value],
            "configuration": {
                "provider_configuration": {
                    "hermes_provider": "custom",
                    "base_url": normalized_endpoint + "/v1",
                    "api_mode": "chat_completions",
                }
            },
        })

    if not discovered:
        print("Aucun nouveau modèle Ollama détecté ; le registre reste inchangé.")
        return 0

    entries.extend(discovered)
    try:
        _write_config(path, document)
    except (OSError, ValueError) as exc:
        print(f"Impossible d'enregistrer les modèles découverts : {exc}", file=sys.stderr)
        return 1

    print(f"{len(discovered)} modèle(s) Ollama ajouté(s) dans {path}. Aucun modèle n'a été téléchargé.")
    print("Les capacités sont limitées à text_generation ; vérifie chaque modèle avant d'ajouter d'autres capacités.")
    return 0


def configure(path: Path, input_fn: Callable[[str], str] = input) -> int:
    """Interactively add one or more models without asking for credentials."""
    if path.exists():
        try:
            load_model_registry(path)
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f"Configuration existante invalide ; aucune modification effectuée : {exc}", file=sys.stderr)
            return 1
    else:
        document = {"version": 1, "models": []}

    entries = document.get("models")
    if not isinstance(entries, list):
        print("La configuration doit contenir une liste 'models'.", file=sys.stderr)
        return 1

    added = 0
    while True:
        print("\nDéclaration d'un modèle déjà configuré dans Hermes.")
        name = input_fn("Nom lisible du modèle : ").strip()
        if not name:
            print("Le nom ne peut pas être vide.", file=sys.stderr)
            return 1
        provider = input_fn("Étiquette du fournisseur (ex. local) [local] : ").strip() or "local"
        model_id = input_fn("Identifiant exact du modèle accepté par Hermes : ").strip()
        if not model_id or model_id.startswith(("REMPLACER_", "REPLACE_WITH_")):
            print("Identifiant invalide. Aucun modèle n'a été enregistré.", file=sys.stderr)
            return 1
        default_id = "local-" + _slug(name)
        stable_id = input_fn(f"Identifiant stable JARVIS [{default_id}] : ").strip() or default_id
        if any(isinstance(item, dict) and item.get("id") == stable_id for item in entries):
            print(f"L'identifiant JARVIS '{stable_id}' existe déjà.", file=sys.stderr)
            return 1
        model_type = _choose_model_type(input_fn)
        capabilities = _choose_capabilities(
            input_fn,
            require_text_generation=model_type not in {ModelType.EMBEDDING, ModelType.RERANKING},
        )
        # Optional per-model overrides; empty answers preserve Hermes' current defaults.
        hermes_provider = input_fn(
            "Fournisseur Hermes à utiliser pour ce modèle (vide = configuration Hermes actuelle) : "
        ).strip()
        base_url = input_fn(
            "URL de base spécifique (vide = configuration Hermes actuelle) : "
        ).strip()
        api_mode = input_fn(
            "Mode API/transport reconnu par Hermes (vide = auto-détection pour un endpoint propre) : "
        ).strip()
        model_entry: dict[str, object] = {
            "id": stable_id,
            "name": name,
            "provider": provider,
            "model_id": model_id,
            "model_type": model_type.value,
            "capabilities": [capability.value for capability in capabilities],
        }
        provider_configuration = {
            key: value
            for key, value in (
                ("hermes_provider", hermes_provider),
                ("base_url", base_url),
                ("api_mode", api_mode),
            )
            if value
        }
        if provider_configuration:
            model_entry["configuration"] = {"provider_configuration": provider_configuration}
        entries.append(model_entry)
        added += 1
        another = input_fn("Ajouter un autre modèle ? [y/N] : ").strip().casefold()
        if another not in {"y", "yes", "o", "oui"}:
            break

    try:
        _write_config(path, document)
    except (OSError, ValueError) as exc:
        print(f"Impossible d'enregistrer le registre : {exc}", file=sys.stderr)
        return 1

    print(f"{added} modèle(s) ajouté(s) dans {path}. Aucun secret n'a été écrit.")
    print("Vérifie le registre avec 'jarvis-doctor', puis teste le fournisseur avec 'jarvis-doctor --live'.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gérer le registre local de modèles JARVIS.")
    parser.add_argument("--path", type=Path, help="chemin du registre JSON (par défaut : JARVIS_MODELS_CONFIG ou .data/models.json)")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("configure", help="ajouter un modèle par questions guidées")
    discover_parser = subparsers.add_parser(
        "discover-ollama", help="découvrir les modèles déjà présents dans un serveur Ollama"
    )
    discover_parser.add_argument(
        "--url",
        default=os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434"),
        help="URL de l'API Ollama (défaut : JARVIS_OLLAMA_URL ou http://127.0.0.1:11434)",
    )
    subparsers.add_parser("list", help="afficher les modèles déclarés")
    subparsers.add_parser("validate", help="valider le fichier de registre")
    args = parser.parse_args(argv)
    path = model_config_path(args.path)

    if args.command == "configure":
        return configure(path, input_fn=input)
    if args.command == "discover-ollama":
        return discover_ollama(path, endpoint=args.url)
    try:
        registry = load_model_registry(path)
    except ValueError as exc:
        print(f"Registre invalide : {exc}", file=sys.stderr)
        return 1
    if args.command == "validate":
        if len(registry) == 0:
            print(f"Aucun modèle déclaré dans {path}; le modèle par défaut du runtime reste disponible.")
        else:
            print(f"Registre valide : {len(registry)} modèle(s) dans {path}.")
        return 0
    if not len(registry):
        print(f"Aucun modèle déclaré dans {path}. Lance 'jarvis-models configure'.")
        return 0
    for model in registry.list():
        capabilities = ", ".join(capability.value for capability in model.capabilities)
        print(f"{model.id} | {model.name} | {model.provider} | {model.model_id} | {model.model_type.value} | {capabilities}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
