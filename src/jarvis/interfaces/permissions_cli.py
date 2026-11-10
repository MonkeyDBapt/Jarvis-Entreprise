"""Owner-operated CLI for persistent JARVIS permissions and approvals."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from jarvis.core import SecurityController, SecurityStore
from jarvis.observability import SQLiteAuditRecorder
from jarvis.runtime.config import data_dir
from jarvis.runtime.services import _load_or_create_owner_approval_token


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis-permissions",
        description="Gestion locale des permissions et approbations humaines JARVIS.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pending", help="Lister les demandes en attente.")
    commands.add_parser("grants", help="Lister les permissions actives.")
    audit = commands.add_parser("audit", help="Consulter le journal d'audit local.")
    audit.add_argument("--limit", type=int, default=50)

    approve = commands.add_parser("approve", help="Approuver explicitement une demande.")
    approve.add_argument("request_id")
    approve.add_argument("--mode", choices=("once", "temporary", "permanent"), default="once")
    approve.add_argument("--duration-seconds", type=int, default=3600)

    deny = commands.add_parser("deny", help="Refuser explicitement une demande.")
    deny.add_argument("request_id")

    grant = commands.add_parser("grant", help="Créer un droit explicite sans demande préalable.")
    grant.add_argument("subject_id")
    grant.add_argument("action")
    grant.add_argument("resource")
    grant.add_argument("--subject-type", choices=("principal", "agent", "team", "tool", "service", "user"), default="principal")
    grant.add_argument("--scope", default="global")
    grant.add_argument("--expires-in", type=int, default=None, help="Durée en secondes ; omis = permanent.")

    revoke = commands.add_parser("revoke", help="Révoquer un droit exact.")
    revoke.add_argument("subject_id")
    revoke.add_argument("action")
    revoke.add_argument("resource")
    revoke.add_argument("--subject-type", choices=("principal", "agent", "team", "tool", "service", "user"), default="principal")
    revoke.add_argument("--scope", default="global")
    return parser


def _confirm(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in {"y", "yes", "o", "oui"}
    except (EOFError, KeyboardInterrupt):
        return False


def _services():
    directory = data_dir()
    store = SecurityStore(directory / "permissions.sqlite3")
    audit = SQLiteAuditRecorder(directory / "audit.sqlite3")
    token = _load_or_create_owner_approval_token(directory / "owner-approval.token")
    controller = SecurityController(store=store, audit_recorder=audit, approval_token=token)
    return controller, token, audit


def _show_request(item: dict[str, object]) -> None:
    print(
        f"{item['request_id']} | {item['status']} | "
        f"{item['subject_type']}:{item['subject_id']} | "
        f"{item['action']} {item['resource']} | scope={item['scope']} | "
        f"kind={item.get('kind', 'permission')} | requested_by={item['requested_by']}"
    )
    if item.get("reason"):
        print(f"  Motif : {item['reason']}")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        security, owner_token, audit = _services()
        if args.command == "pending":
            requests = security.list_approval_requests(status="pending")
            if not requests:
                print("Aucune demande d'approbation en attente.")
            for item in requests:
                _show_request(item)
            return 0

        if args.command == "audit":
            if not 1 <= args.limit <= 1000:
                print("--limit doit être compris entre 1 et 1000.")
                return 2
            events = audit.events()
            for event in events[-args.limit:]:
                print(
                    f"{event.timestamp.isoformat()} | {event.event_type.value} | "
                    f"actor={event.actor_id or '-'} | {event.action} | "
                    f"outcome={event.outcome or '-'}"
                )
                if event.reason:
                    print(f"  Motif : {event.reason}")
            if not events:
                print("Aucun événement d'audit.")
            return 0

        if args.command == "grants":
            grants = security.list_grants()
            if not grants:
                print("Aucune permission active.")
            for item in grants:
                print(
                    f"{item.get('grant_id', '?')} | "
                    f"{item['subject_type']}:{item['subject_id']} | "
                    f"{item['action']} {item['resource']} | scope={item['scope']} | "
                    f"expires={item.get('expires_at') or 'never'} | "
                    f"uses={item.get('remaining_uses') if item.get('remaining_uses') is not None else 'unlimited'}"
                )
            return 0

        if args.command in {"approve", "deny"}:
            pending = {
                item["request_id"]: item
                for item in security.list_approval_requests(status="pending")
            }
            item = pending.get(args.request_id)
            if item is None:
                print("Demande absente, expirée ou déjà traitée.")
                return 2
            _show_request(item)
            if args.command == "approve":
                if item.get("kind") == "action" and args.mode != "once":
                    print("Une approbation d'action supervisée est obligatoirement ponctuelle.")
                    return 2
                print(f"Portée de l'accord : {args.mode}")
                if item.get("kind") == "action":
                    print("Cette validation autorisera une seule reprise de l'action supervisée.")
                if args.mode == "once":
                    print("Le droit sera consommable une seule fois et expirera après 15 minutes.")
                elif args.mode == "temporary":
                    print(f"Le droit expirera après {args.duration_seconds} seconde(s).")
                else:
                    print("Le droit sera permanent jusqu'à révocation.")
            if not _confirm("Confirmer cette décision ?"):
                print("Aucune modification effectuée.")
                return 1
            result = security.decide_approval(
                args.request_id,
                approval_token=owner_token,
                approve=args.command == "approve",
                grant_mode=getattr(args, "mode", "once"),
                duration_seconds=getattr(args, "duration_seconds", 3600),
                decision_reason="Décision explicite via la CLI locale.",
            )
            print(f"Demande {result['status']} : {result['request_id']}")
            return 0

        if args.command == "grant":
            expiry = f"{args.expires_in} seconde(s)" if args.expires_in else "permanent"
            print(
                f"Droit demandé : {args.subject_type}:{args.subject_id} → "
                f"{args.action} {args.resource} (scope={args.scope}, {expiry})"
            )
            if not _confirm("Créer ce droit ?"):
                print("Aucune modification effectuée.")
                return 1
            security.allow(
                args.subject_id, args.action, args.resource,
                subject_type=args.subject_type, scope=args.scope,
                expires_in_seconds=args.expires_in,
                owner_token=owner_token,
            )
            print("Permission créée.")
            return 0

        if args.command == "revoke":
            print(
                f"Révocation : {args.subject_type}:{args.subject_id} → "
                f"{args.action} {args.resource} (scope={args.scope})"
            )
            if not _confirm("Révoquer ce droit ?"):
                print("Aucune modification effectuée.")
                return 1
            security.revoke(
                args.subject_id, args.action, args.resource,
                subject_type=args.subject_type, scope=args.scope,
                owner_token=owner_token,
            )
            print("Révocation appliquée.")
            return 0
    except Exception as exc:
        print(f"Erreur permissions JARVIS : {type(exc).__name__}: {exc}")
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
