"""Interactive CLI for declaring models already configured in Hermes."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from urllib.error import URLError
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .config_loader import load_model_registry, model_config_path
from .model import ModelCapability, ModelType


_CAPABILITY_CHOICES = tuple(ModelCapability)
_MODEL_TYPE_CHOICES = tuple(ModelType)
MAX_REMOTE_MODEL_CATALOG_BYTES = 2 * 1024 * 1024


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
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        print(
            "URL Ollama invalide : utilise une URL HTTP(S) de base sans identifiants, chemin, paramètres ni fragment.",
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
            raw_payload = response.read(MAX_REMOTE_MODEL_CATALOG_BYTES + 1)
        if len(raw_payload) > MAX_REMOTE_MODEL_CATALOG_BYTES:
            print(
                f"Le catalogue Ollama dépasse la limite de {MAX_REMOTE_MODEL_CATALOG_BYTES} octets.",
                file=sys.stderr,
            )
            return 1
        payload = json.loads(raw_payload.decode("utf-8"))
    except (OSError, TimeoutError, ValueError, UnicodeDecodeError) as exc:
        print(f"Découverte Ollama impossible ({normalized_endpoint}) : {type(exc).__name__}.", file=sys.stderr)
        return 1

    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        print("Réponse Ollama invalide : la liste 'models' est absente.", file=sys.stderr)
        return 1
    if len(payload["models"]) > 500:
        print("Le catalogue Ollama contient plus de 500 modèles ; réduis le catalogue côté fournisseur.", file=sys.stderr)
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
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name.strip()) > 200
            or any(ord(character) < 32 or ord(character) == 127 for character in name)
        ):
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


def discover_openai_compatible(
    path: Path,
    base_url: str,
    *,
    provider_label: str = "custom",
    hermes_provider: str = "openai-api",
    api_mode: str = "chat_completions",
    api_key_env: str | None = None,
    timeout: float = 5.0,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Discover models from an explicitly selected OpenAI-compatible endpoint.

    Each model requires user confirmation because a /models catalog does not
    reliably distinguish text-generation models from embeddings or other types.
    API keys are read from the environment for the request and are never persisted.
    """
    if not 0 < timeout <= 30:
        print("Le timeout doit être compris entre 0 et 30 secondes.", file=sys.stderr)
        return 1
    for field_name, value in (
        ("provider", provider_label),
        ("hermes_provider", hermes_provider),
        ("api_mode", api_mode),
    ):
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value.strip()) > 100
            or any(ord(character) < 32 for character in value)
        ):
            print(f"Le champ {field_name} doit contenir de 1 à 100 caractères sans contrôle.", file=sys.stderr)
            return 1
    provider_label = provider_label.strip()
    hermes_provider = hermes_provider.strip()
    api_mode = api_mode.strip()
    if not isinstance(base_url, str) or not base_url.strip() or any(ord(character) < 32 or character.isspace() for character in base_url):
        print("L'URL de base doit être un texte HTTP(S) non vide sans caractères de contrôle.", file=sys.stderr)
        return 1

    try:
        parsed = urlsplit(base_url.strip())
        _ = parsed.port
    except ValueError as exc:
        print(f"URL de base invalide : {exc}", file=sys.stderr)
        return 1
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path.rstrip("/").casefold().endswith("/models")
    ):
        print(
            "URL invalide : indique une base HTTP(S) sans identifiants, paramètres, fragment ni suffixe /models.",
            file=sys.stderr,
        )
        return 1

    api_key: str | None = None
    if api_key_env:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", api_key_env):
            print("--api-key-env doit être un nom de variable d'environnement valide.", file=sys.stderr)
            return 1
        api_key = os.environ.get(api_key_env)
        if not api_key or not api_key.strip():
            print(f"La variable {api_key_env} n'est pas définie ; aucune requête n'a été envoyée.", file=sys.stderr)
            return 1
        if "\r" in api_key or "\n" in api_key:
            print(f"La variable {api_key_env} contient des caractères non autorisés.", file=sys.stderr)
            return 1

    if path.exists():
        try:
            load_model_registry(path)
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, UnicodeError) as exc:
            print(f"Registre existant invalide ; aucune modification effectuée : {exc}", file=sys.stderr)
            return 1
    else:
        document = {"version": 1, "models": []}
    entries = document.get("models")
    if not isinstance(entries, list):
        print("Le registre doit contenir une liste 'models'.", file=sys.stderr)
        return 1

    normalized_base_url = base_url.strip().rstrip("/")
    headers = {"Accept": "application/json"}
    if api_key is not None:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        request = Request(normalized_base_url + "/models", headers=headers, method="GET")
        with urlopen(request, timeout=timeout) as response:
            raw_payload = response.read(MAX_REMOTE_MODEL_CATALOG_BYTES + 1)
        if len(raw_payload) > MAX_REMOTE_MODEL_CATALOG_BYTES:
            print(
                f"Le catalogue dépasse la limite de {MAX_REMOTE_MODEL_CATALOG_BYTES} octets.",
                file=sys.stderr,
            )
            return 1
        payload = json.loads(raw_payload.decode("utf-8"))
    except (OSError, URLError, TimeoutError, UnicodeDecodeError, ValueError) as exc:
        print(f"Découverte impossible sur {normalized_base_url} : {type(exc).__name__}.", file=sys.stderr)
        return 1

    if not isinstance(payload, dict):
        print("Réponse invalide : un objet JSON est attendu.", file=sys.stderr)
        return 1
    candidates = payload.get("data", payload.get("models"))
    if not isinstance(candidates, list):
        print("Réponse invalide : liste 'data' ou 'models' absente.", file=sys.stderr)
        return 1
    if len(candidates) > 500:
        print("Le catalogue contient plus de 500 modèles ; réduis le catalogue côté fournisseur.", file=sys.stderr)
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
    seen_pairs: set[tuple[str, str]] = set()
    candidate_ids: set[str] = set()
    provider_slug = _slug(provider_label)
    for item in candidates:
        if not isinstance(item, dict):
            continue
        model_id = item.get("id") or item.get("name")
        if not isinstance(model_id, str) or not model_id.strip() or len(model_id.strip()) > 200 or any(ord(character) < 32 or ord(character) == 127 for character in model_id):
            continue
        model_id = model_id.strip()
        pair = (provider_label, model_id)
        if pair in existing_pairs or pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        answer = input_fn(
            f"Importer '{model_id}' comme modèle de génération de texte ? [y/N] : "
        ).strip().casefold()
        if answer not in {"y", "yes", "o", "oui"}:
            continue

        base_id = f"remote-{provider_slug}-{_slug(model_id)}"
        stable_id = base_id
        suffix = 2
        while stable_id in existing_ids or stable_id in candidate_ids:
            stable_id = f"{base_id}-{suffix}"
            suffix += 1
        candidate_ids.add(stable_id)
        discovered.append({
            "id": stable_id,
            "name": model_id,
            "provider": provider_label.strip(),
            "model_id": model_id,
            "model_type": ModelType.LLM.value,
            "capabilities": [ModelCapability.TEXT_GENERATION.value],
            "configuration": {
                "provider_configuration": {
                    "hermes_provider": hermes_provider.strip(),
                    "base_url": normalized_base_url,
                    "api_mode": api_mode.strip(),
                }
            },
        })

    if not discovered:
        print("Aucun nouveau modèle sélectionné ; le registre reste inchangé.")
        return 0
    entries.extend(discovered)
    try:
        _write_config(path, document)
    except (OSError, ValueError) as exc:
        print(f"Impossible d'enregistrer les modèles découverts : {exc}", file=sys.stderr)
        return 1

    print(
        f"{len(discovered)} modèle(s) ajouté(s) depuis {normalized_base_url}. "
        "Aucune clé API n'a été enregistrée."
    )
    print("Vérifie chaque modèle avec 'jarvis-doctor --live --model-selection <id>'.")
    return 0



def discover_hermes_provider(
    path: Path,
    provider: str,
    *,
    force_refresh: bool = False,
    timeout: float = 20.0,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Import explicitly confirmed model IDs from Hermes' provider catalog."""
    if (
        not isinstance(provider, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", provider.strip())
    ):
        print("Identifiant de fournisseur invalide.", file=sys.stderr)
        return 1
    if not 0 < timeout <= 60:
        print("Le timeout doit être compris entre 0 et 60 secondes.", file=sys.stderr)
        return 1

    if path.exists():
        try:
            load_model_registry(path)
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError, UnicodeError) as exc:
            print(f"Registre existant invalide ; aucune modification effectuée ({type(exc).__name__}).", file=sys.stderr)
            return 1
    else:
        document = {"version": 1, "models": []}
    entries = document.get("models")
    if not isinstance(entries, list):
        print("Le registre doit contenir une liste 'models'.", file=sys.stderr)
        return 1

    try:
        from jarvis.runtime import HermesAdapter

        resolved_provider, models = HermesAdapter().list_provider_models(
            provider,
            force_refresh=force_refresh,
            timeout=timeout,
        )
    except Exception as exc:
        print(
            f"Découverte Hermes impossible ({type(exc).__name__}). "
            "Vérifie que Hermes est installé et que le fournisseur est reconnu.",
            file=sys.stderr,
        )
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
    candidate_ids: set[str] = set()
    seen_models: set[str] = set()
    provider_slug = _slug(resolved_provider)
    for model_id in models:
        if model_id in seen_models:
            continue
        seen_models.add(model_id)
        if (resolved_provider, model_id) in existing_pairs:
            continue
        answer = input_fn(
            f"Importer '{model_id}' depuis Hermes/{resolved_provider} comme modèle de génération de texte ? [y/N] : "
        ).strip().casefold()
        if answer not in {"y", "yes", "o", "oui"}:
            continue

        base_id = f"hermes-{provider_slug}-{_slug(model_id)}"
        stable_id = base_id
        suffix = 2
        while stable_id in existing_ids or stable_id in candidate_ids:
            stable_id = f"{base_id}-{suffix}"
            suffix += 1
        candidate_ids.add(stable_id)
        discovered.append({
            "id": stable_id,
            "name": model_id,
            "provider": resolved_provider,
            "model_id": model_id,
            "model_type": ModelType.LLM.value,
            "capabilities": [ModelCapability.TEXT_GENERATION.value],
            "configuration": {
                "provider_configuration": {"hermes_provider": resolved_provider}
            },
        })

    if not discovered:
        print("Aucun nouveau modèle sélectionné ; le registre reste inchangé.")
        return 0
    entries.extend(discovered)
    try:
        _write_config(path, document)
    except (OSError, ValueError) as exc:
        print(f"Impossible d'enregistrer les modèles découverts ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"{len(discovered)} modèle(s) ajouté(s) depuis le catalogue Hermes/{resolved_provider}.")
    print("Aucune clé API n'a été enregistrée ; vérifie chaque modèle avec jarvis-doctor --live.")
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
    hermes_discover_parser = subparsers.add_parser(
        "discover-hermes-provider",
        help="importer les modèles confirmés du catalogue d'un fournisseur Hermes",
    )
    hermes_discover_parser.add_argument("--provider", required=True, help="identifiant du fournisseur Hermes")
    hermes_discover_parser.add_argument(
        "--refresh", action="store_true", help="forcer l'actualisation du catalogue côté Hermes"
    )
    hermes_discover_parser.add_argument(
        "--timeout", type=float, default=20.0, help="délai maximal de découverte (1–60 secondes)"
    )
    compatible_parser = subparsers.add_parser(
        "discover-openai-compatible",
        help="découvrir des modèles depuis un endpoint explicitement choisi compatible OpenAI",
    )
    compatible_parser.add_argument("--url", required=True, help="URL de base, par exemple http://127.0.0.1:1234/v1")
    compatible_parser.add_argument("--provider", default="custom", help="étiquette JARVIS du fournisseur")
    compatible_parser.add_argument("--hermes-provider", default="openai-api", help="identifiant de fournisseur Hermes")
    compatible_parser.add_argument("--api-mode", default="chat_completions", help="mode API Hermes")
    compatible_parser.add_argument("--api-key-env", help="nom de variable d'environnement contenant la clé API (jamais enregistrée)")
    compatible_parser.add_argument("--timeout", type=float, default=5.0, help="timeout de la requête de catalogue (max 30 s)")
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
    if args.command == "discover-hermes-provider":
        return discover_hermes_provider(
            path,
            args.provider,
            force_refresh=args.refresh,
            timeout=args.timeout,
            input_fn=input,
        )
    if args.command == "discover-openai-compatible":
        return discover_openai_compatible(
            path,
            args.url,
            provider_label=args.provider,
            hermes_provider=args.hermes_provider,
            api_mode=args.api_mode,
            api_key_env=args.api_key_env,
            timeout=args.timeout,
            input_fn=input,
        )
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
