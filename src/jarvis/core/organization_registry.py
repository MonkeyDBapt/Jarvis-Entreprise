"""Validated persistent organization manifest for JARVIS Enterprise.

The manifest stores only organizational metadata and agent identifiers. Agent
definitions and executable permissions remain authoritative in their own
registries and are never created or granted by this file.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .organization import Organization, Pole, Team

MAX_FILE_BYTES = 1_048_576
MAX_POLES = 50
MAX_TEAMS_PER_POLE = 100
MAX_AGENTS_PER_TEAM = 100
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_AGENT_ID_PATTERN = re.compile(r"^(?:custom/)?[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")
_SUSPICIOUS_TEXT_PATTERN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|bearer[_-]?token|client[_-]?secret|private[_-]?key|authorization|credential|password)\s*[:=])",
    re.IGNORECASE,
)


def organization_config_path(path: str | Path | None = None) -> Path:
    """Resolve the organization manifest path without creating it."""
    if path is not None:
        return Path(path).expanduser().resolve()
    configured = os.environ.get("JARVIS_ORGANIZATION_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    data_root = Path(os.environ.get("JARVIS_DATA_DIR", ".data")).expanduser().resolve()
    return (data_root / "organization.json").resolve()


def _validate_text(value: object, label: str, *, maximum: int, required: bool = False) -> str:
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"{label} is invalid")
    if any(ord(character) < 32 or ord(character) == 127 or 0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ValueError(f"{label} contains control characters")
    if _SUSPICIOUS_TEXT_PATTERN.search(value):
        raise ValueError(f"{label} contains a URL or a secret-like value")
    return value.strip()


def validate_organization_manifest(document: object) -> dict[str, Any]:
    """Validate and normalize a versioned organization manifest."""
    if not isinstance(document, dict):
        raise ValueError("organization manifest must be a JSON object")
    unknown = set(document) - {"version", "poles"}
    if unknown:
        raise ValueError("unknown organization fields: " + ", ".join(sorted(unknown)))
    if type(document.get("version", 1)) is not int or document.get("version", 1) != 1:
        raise ValueError("unsupported organization manifest version")
    raw_poles = document.get("poles")
    if not isinstance(raw_poles, list) or len(raw_poles) > MAX_POLES:
        raise ValueError(f"poles must be a list containing at most {MAX_POLES} entries")

    poles: list[dict[str, Any]] = []
    pole_ids: set[str] = set()
    for pole_index, raw_pole in enumerate(raw_poles):
        if not isinstance(raw_pole, dict) or set(raw_pole) - {"id", "name", "description", "teams"}:
            raise ValueError(f"pole {pole_index} has an invalid shape")
        pole_id = raw_pole.get("id")
        if not isinstance(pole_id, str) or not _ID_PATTERN.fullmatch(pole_id):
            raise ValueError(f"pole {pole_index} has an invalid id")
        if pole_id in pole_ids:
            raise ValueError(f"duplicate pole id: {pole_id}")
        pole_ids.add(pole_id)
        name = _validate_text(raw_pole.get("name"), f"pole {pole_id} name", maximum=120, required=True)
        description = _validate_text(raw_pole.get("description", ""), f"pole {pole_id} description", maximum=500)
        raw_teams = raw_pole.get("teams", [])
        if not isinstance(raw_teams, list) or len(raw_teams) > MAX_TEAMS_PER_POLE:
            raise ValueError(f"pole {pole_id} teams must be a list of at most {MAX_TEAMS_PER_POLE} entries")
        teams: list[dict[str, Any]] = []
        team_ids: set[str] = set()
        for team_index, raw_team in enumerate(raw_teams):
            if not isinstance(raw_team, dict) or set(raw_team) - {"id", "name", "description", "agent_ids"}:
                raise ValueError(f"team {team_index} in pole {pole_id} has an invalid shape")
            team_id = raw_team.get("id")
            if not isinstance(team_id, str) or not _ID_PATTERN.fullmatch(team_id):
                raise ValueError(f"team {team_index} in pole {pole_id} has an invalid id")
            if team_id in team_ids:
                raise ValueError(f"duplicate team id {team_id} in pole {pole_id}")
            team_ids.add(team_id)
            team_name = _validate_text(raw_team.get("name"), f"team {team_id} name", maximum=120, required=True)
            team_description = _validate_text(raw_team.get("description", ""), f"team {team_id} description", maximum=500)
            raw_agent_ids = raw_team.get("agent_ids", [])
            if not isinstance(raw_agent_ids, list) or len(raw_agent_ids) > MAX_AGENTS_PER_TEAM:
                raise ValueError(f"team {team_id} agent_ids must be a list of at most {MAX_AGENTS_PER_TEAM} entries")
            agent_ids: list[str] = []
            for agent_id in raw_agent_ids:
                if not isinstance(agent_id, str) or not _AGENT_ID_PATTERN.fullmatch(agent_id):
                    raise ValueError(f"team {team_id} contains an invalid agent id")
                if any(part in {"", ".", ".."} for part in agent_id.split("/")):
                    raise ValueError(f"team {team_id} contains an invalid agent id path")
                if agent_id in agent_ids:
                    raise ValueError(f"team {team_id} contains duplicate agent id {agent_id}")
                agent_ids.append(agent_id)
            teams.append({
                "id": team_id,
                "name": team_name,
                "description": team_description,
                "agent_ids": agent_ids,
            })
        poles.append({
            "id": pole_id,
            "name": name,
            "description": description,
            "teams": teams,
        })
    return {"version": 1, "poles": poles}


def load_organization_manifest(path: str | Path | None = None) -> dict[str, Any]:
    """Load the validated manifest; a missing file means an empty organization."""
    config_path = organization_config_path(path)
    if not config_path.exists():
        return {"version": 1, "poles": []}
    try:
        if config_path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"organization manifest exceeds {MAX_FILE_BYTES} bytes")
        document = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("unable to read organization manifest") from exc
    return validate_organization_manifest(document)


def save_organization_manifest(
    document: object,
    path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate and atomically persist organizational metadata."""
    normalized = validate_organization_manifest(document)
    serialized = json.dumps(normalized, ensure_ascii=False, indent=2) + "\n"
    if len(serialized.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError(f"organization manifest exceeds {MAX_FILE_BYTES} bytes")
    config_path = organization_config_path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=config_path.name + ".",
            suffix=".tmp",
            dir=config_path.parent,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(serialized)
        validate_organization_manifest(json.loads(temporary_path.read_text(encoding="utf-8")))
        os.replace(temporary_path, config_path)
        temporary_path = None
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("unable to save organization manifest") from exc
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return load_organization_manifest(config_path)


def build_organization(manifest: dict[str, Any] | None = None) -> Organization:
    """Build an in-memory organization skeleton; agent definitions are resolved separately."""
    validated = validate_organization_manifest(manifest or {"version": 1, "poles": []})
    organization = Organization(id="jarvis", name="JARVIS Enterprise")
    for pole_data in validated["poles"]:
        pole = Pole(
            id=pole_data["id"],
            name=pole_data["name"],
            description=pole_data["description"],
        )
        for team_data in pole_data["teams"]:
            pole.add_team(Team(
                id=team_data["id"],
                name=team_data["name"],
                description=team_data["description"],
            ))
        organization.add_pole(pole)
    return organization


__all__ = [
    "build_organization",
    "load_organization_manifest",
    "organization_config_path",
    "save_organization_manifest",
    "validate_organization_manifest",
]
