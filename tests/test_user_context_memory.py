import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_retriever import MemorySearchResult
from jarvis.memory import SQLiteMemoryRetriever, SQLiteMemoryStore, UserContextCategory, UserContextItem, UserContextMemory
from jarvis.memory.lifecycle import expiration_metadata
from jarvis.memory.retention import MemoryRetentionPolicy


class UserContextMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        path = Path(self.tempdir.name) / "memory.sqlite3"
        self.store = SQLiteMemoryStore(path)
        self.retriever = SQLiteMemoryRetriever(path)
        self.memory = UserContextMemory(self.store, self.retriever)

    def tearDown(self) -> None:
        self.retriever.close()
        self.store.close()
        self.tempdir.cleanup()

    def test_retention_policy_is_opt_in_and_applies_per_category(self) -> None:
        policy = MemoryRetentionPolicy({"preference": 7})
        managed = UserContextMemory(self.store, self.retriever, retention_policy=policy)

        preference = managed.remember(
            UserContextItem("Préférence temporaire", UserContextCategory.PREFERENCE, "user-retention")
        )
        project = managed.remember(
            UserContextItem("Projet sans limite", UserContextCategory.PROJECT, "user-retention")
        )

        self.assertEqual(preference.metadata["retention_policy_days"], 7)
        created = datetime.fromisoformat(preference.metadata["created_at"])
        expires = datetime.fromisoformat(preference.metadata["expires_at"])
        self.assertGreaterEqual(expires - created, timedelta(days=6, hours=23))
        self.assertLessEqual(expires - created, timedelta(days=7, seconds=2))
        self.assertNotIn("expires_at", project.metadata)
        self.assertNotIn("retention_policy_days", project.metadata)

    def test_retention_policy_renews_only_policy_managed_expiration_on_update(self) -> None:
        policy = MemoryRetentionPolicy({"preference": 7})
        managed = UserContextMemory(self.store, self.retriever, retention_policy=policy)
        memory = managed.remember(
            UserContextItem("Ancienne préférence", UserContextCategory.PREFERENCE, "user-retention")
        )
        old_expiration = memory.metadata["expires_at"]
        updated = managed.remember(
            UserContextItem(
                "Préférence modifiée",
                UserContextCategory.PREFERENCE,
                "user-retention",
                memory_id=memory.id,
            )
        )
        self.assertGreaterEqual(updated.metadata["expires_at"], old_expiration)
        self.assertEqual(updated.metadata["retention_policy_days"], 7)

        manual = self.store.get(updated.id)
        assert manual is not None
        manual.metadata.update(expiration_metadata(datetime.now(timezone.utc) + timedelta(days=2)))
        manual.metadata.pop("retention_policy_days", None)
        self.store.save(manual)
        updated_manual = managed.remember(
            UserContextItem(
                "Expiration manuelle conservée",
                UserContextCategory.PREFERENCE,
                "user-retention",
                memory_id=manual.id,
            )
        )
        self.assertNotIn("retention_policy_days", updated_manual.metadata)
        self.assertEqual(
            updated_manual.metadata["expires_at"],
            manual.metadata["expires_at"],
        )

    def test_user_context_reads_retention_policy_from_environment(self) -> None:
        with patch.dict("os.environ", {"JARVIS_MEMORY_RETENTION_DAYS_CONVERSATION": "14"}):
            managed = UserContextMemory(self.store, self.retriever)
            memory = managed.remember(
                UserContextItem("Contexte à durée limitée", UserContextCategory.CONVERSATION, "user-env")
            )
        self.assertEqual(memory.metadata["retention_policy_days"], 14)
        self.assertIn("expires_at", memory.metadata)

    def test_retention_policy_environment_validation(self) -> None:
        policy = MemoryRetentionPolicy.from_environment({
            "JARVIS_MEMORY_RETENTION_DAYS_PREFERENCE": "30",
            "JARVIS_MEMORY_RETENTION_DAYS_PROJECT": "365",
        })
        self.assertEqual(policy.days_for("preference"), 30)
        self.assertEqual(policy.days_for("project"), 365)
        self.assertIsNone(policy.days_for("profile"))
        for invalid in ("0", "-1", "abc", "36501"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    MemoryRetentionPolicy.from_environment({
                        "JARVIS_MEMORY_RETENTION_DAYS_PREFERENCE": invalid,
                    })

    def test_context_is_scoped_to_user_and_project(self) -> None:
        self.memory.remember(UserContextItem("Python", UserContextCategory.PREFERENCE, "user-1", project_id="p1"))
        self.memory.remember(UserContextItem("Réponses courtes", UserContextCategory.PREFERENCE, "user-1"))
        self.memory.remember(UserContextItem("Minecraft", UserContextCategory.PROJECT, "user-2", project_id="p1"))
        self.assertEqual([m.content for m in self.memory.search("Python", user_id="user-1", project_id="p1")], ["Python"])
        self.assertEqual(self.memory.search("Python", user_id="user-2", project_id="p1"), [])
        self.assertEqual(self.memory.search("Python", user_id="user-1", project_id="p2"), [])
        self.assertEqual([m.content for m in self.memory.search("Réponses", user_id="user-1", project_id="p2")], ["Réponses courtes"])

    def test_list_items_includes_global_and_project_scope_but_not_other_projects(self) -> None:
        self.memory.remember(UserContextItem("Profil global", UserContextCategory.PROFILE, "user-1"))
        self.memory.remember(UserContextItem("Projet un", UserContextCategory.PROJECT, "user-1", project_id="p1"))
        self.memory.remember(UserContextItem("Projet deux", UserContextCategory.PROJECT, "user-1", project_id="p2"))
        self.memory.remember(UserContextItem("Autre utilisateur", UserContextCategory.PROFILE, "user-2", project_id="p1"))
        self.memory.remember(
            UserContextItem("Secret", UserContextCategory.PROFILE, "user-1", project_id="p1", sensitive=True),
            allow_sensitive=True,
        )

        items = self.memory.list_items(user_id="user-1", project_id="p1")
        self.assertEqual({item.content for item in items}, {"Profil global", "Projet un"})
        self.assertTrue(all(item.user_id == "user-1" for item in items))
        self.assertNotIn("Secret", {item.content for item in items})
        self.assertEqual(
            {item.content for item in self.memory.list_items(user_id="user-1", project_id="p1", allow_sensitive=True)},
            {"Profil global", "Projet un", "Secret"},
        )

    def test_categories_and_context_are_explicit(self) -> None:
        self.memory.remember(UserContextItem("Préfère les réponses courtes", UserContextCategory.PREFERENCE, "user-1"))
        self.memory.remember(UserContextItem("Projet JARVIS", UserContextCategory.PROJECT, "user-1"))
        results = self.memory.search("Projet", user_id="user-1", categories=[UserContextCategory.PROJECT])
        self.assertEqual([m.metadata["category"] for m in results], ["project"])

    def test_sensitive_context_requires_explicit_permission(self) -> None:
        item = UserContextItem("donnée sensible", UserContextCategory.PROFILE, "user-1", sensitive=True)
        with self.assertRaises(PermissionError):
            self.memory.remember(item)
        self.memory.remember(item, allow_sensitive=True)

    def test_sensitive_context_is_not_retrieved_without_explicit_permission(self) -> None:
        item = UserContextItem("secret context", UserContextCategory.PROFILE, "user-1", sensitive=True)
        self.memory.remember(item, allow_sensitive=True)
        self.assertEqual(self.memory.search("secret", user_id="user-1"), [])
        self.assertEqual([m.content for m in self.memory.search("secret", user_id="user-1", allow_sensitive=True)], ["secret context"])
        self.assertEqual(self.memory.build_context("secret", user_id="user-1"), "")
        self.assertEqual(self.memory.build_context("secret", user_id="user-1", allow_sensitive=True), "[profile] secret context")

    def test_user_can_forget_only_own_context(self) -> None:
        memory = self.memory.remember(UserContextItem("préférence", UserContextCategory.PREFERENCE, "user-1"))
        with self.assertRaises(PermissionError):
            self.memory.forget(memory.id, user_id="user-2")
        self.assertTrue(self.memory.forget(memory.id, user_id="user-1"))
        self.assertIsNone(self.store.get(memory.id))

    def test_exact_duplicate_returns_existing_memory(self) -> None:
        item = UserContextItem("Réponses courtes", UserContextCategory.PREFERENCE, "user-1")
        first = self.memory.remember(item)
        second = self.memory.remember(item)
        self.assertEqual(second.id, first.id)
        self.assertEqual(self.store.count(), 1)

    def test_archived_duplicate_does_not_block_new_active_memory(self) -> None:
        item = UserContextItem("Préférence archivée", UserContextCategory.PREFERENCE, "user-1")
        archived = self.memory.remember(item)
        stored = self.store.get(archived.id)
        assert stored is not None
        stored.metadata["lifecycle_state"] = "archived"
        self.store.save(stored)

        replacement = self.memory.remember(item)

        self.assertNotEqual(replacement.id, archived.id)
        self.assertEqual(self.store.count(), 2)
        self.assertEqual(
            [memory.id for memory in self.memory.search("Préférence archivée", user_id="user-1")],
            [replacement.id],
        )

    def test_expired_duplicate_does_not_block_new_active_memory(self) -> None:
        item = UserContextItem("Préférence expirée", UserContextCategory.PREFERENCE, "user-1")
        expired = self.memory.remember(item)
        stored = self.store.get(expired.id)
        assert stored is not None
        stored.metadata.update(expiration_metadata(datetime.now(timezone.utc) - timedelta(seconds=1)))
        self.store.save(stored)

        replacement = self.memory.remember(item)

        self.assertNotEqual(replacement.id, expired.id)
        self.assertEqual(self.store.count(), 2)
        self.assertEqual(
            [memory.id for memory in self.memory.search("Préférence expirée", user_id="user-1")],
            [replacement.id],
        )

    def test_search_excludes_archived_memory_even_if_retriever_returns_it(self) -> None:
        archived = self.memory.remember(
            UserContextItem("Préférence archivée en recherche", UserContextCategory.PREFERENCE, "user-1")
        )
        archived.metadata["lifecycle_state"] = "archived"
        self.store.save(archived)
        result = MemorySearchResult(memory=archived, score=1.0)

        with patch.object(self.retriever, "search", return_value=[result]):
            self.assertEqual(
                self.memory.search("Préférence archivée en recherche", user_id="user-1"),
                [],
            )

    def test_search_excludes_expired_memory_even_if_retriever_returns_it(self) -> None:
        expired = self.memory.remember(
            UserContextItem("Préférence expirée en recherche", UserContextCategory.PREFERENCE, "user-1")
        )
        expired.metadata.update(expiration_metadata(datetime.now(timezone.utc) - timedelta(seconds=1)))
        self.store.save(expired)
        result = MemorySearchResult(memory=expired, score=1.0)

        with patch.object(self.retriever, "search", return_value=[result]):
            self.assertEqual(
                self.memory.search("Préférence expirée en recherche", user_id="user-1"),
                [],
            )

    def test_same_content_in_another_project_is_not_a_duplicate(self) -> None:
        first = self.memory.remember(
            UserContextItem("Contexte identique", UserContextCategory.PROJECT, "user-1", project_id="p1")
        )
        second = self.memory.remember(
            UserContextItem("Contexte identique", UserContextCategory.PROJECT, "user-1", project_id="p2")
        )
        self.assertNotEqual(first.id, second.id)

    def test_update_preserves_creation_time_and_changes_content(self) -> None:
        original = self.memory.remember(
            UserContextItem("Ancienne préférence", UserContextCategory.PREFERENCE, "user-1")
        )
        created_at = original.metadata["created_at"]
        updated = self.memory.update(
            original.id,
            UserContextItem("Nouvelle préférence", UserContextCategory.PREFERENCE, "user-1"),
            user_id="user-1",
        )
        self.assertEqual(updated.id, original.id)
        self.assertEqual(updated.content, "Nouvelle préférence")
        self.assertEqual(updated.metadata["created_at"], created_at)
        self.assertIn("updated_at", updated.metadata)
        self.assertEqual(self.store.count(), 1)

    def test_update_rejects_another_users_memory(self) -> None:
        original = self.memory.remember(
            UserContextItem("Préférence privée", UserContextCategory.PREFERENCE, "user-1")
        )
        with self.assertRaises(PermissionError):
            self.memory.update(
                original.id,
                UserContextItem("Contenu détourné", UserContextCategory.PREFERENCE, "user-2"),
                user_id="user-2",
            )
        self.assertEqual(self.store.get(original.id).content, "Préférence privée")

    def test_sensitive_memory_cannot_be_downgraded_without_permission(self) -> None:
        original = self.memory.remember(
            UserContextItem(
                "Secret à conserver",
                UserContextCategory.PROFILE,
                "user-1",
                sensitive=True,
            ),
            allow_sensitive=True,
        )
        with self.assertRaises(PermissionError):
            self.memory.update(
                original.id,
                UserContextItem(
                    "Secret modifié",
                    UserContextCategory.PROFILE,
                    "user-1",
                    sensitive=False,
                ),
                user_id="user-1",
                allow_sensitive=False,
            )
        unchanged = self.store.get(original.id)
        self.assertIsNotNone(unchanged)
        self.assertEqual(unchanged.content, "Secret à conserver")
        self.assertTrue(unchanged.metadata["sensitive"])

    def test_sensitive_memory_update_requires_permission_even_when_kept_sensitive(self) -> None:
        original = self.memory.remember(
            UserContextItem("Secret", UserContextCategory.PROFILE, "user-1", sensitive=True),
            allow_sensitive=True,
        )
        with self.assertRaises(PermissionError):
            self.memory.update(
                original.id,
                UserContextItem("Secret actualisé", UserContextCategory.PROFILE, "user-1", sensitive=True),
                user_id="user-1",
                allow_sensitive=False,
            )
        updated = self.memory.update(
            original.id,
            UserContextItem("Secret actualisé", UserContextCategory.PROFILE, "user-1", sensitive=True),
            user_id="user-1",
            allow_sensitive=True,
        )
        self.assertEqual(updated.content, "Secret actualisé")
        self.assertTrue(updated.metadata["sensitive"])

    def test_search_rejects_retriever_results_from_another_owner(self) -> None:
        from unittest.mock import patch

        foreign = self.memory.remember(
            UserContextItem("Secret autre utilisateur", UserContextCategory.PROFILE, "user-2")
        )
        result = MemorySearchResult(memory=foreign, score=10.0)
        with patch.object(self.retriever, "search", return_value=[result]):
            self.assertEqual(self.memory.search("Secret", user_id="user-1"), [])

    def test_search_rejects_inconsistent_scope_even_when_metadata_claims_owner(self) -> None:
        inconsistent = Memory(
            id="inconsistent-scope",
            content="Contexte mal rattaché",
            memory_type=MemoryType.LONG_TERM,
            scope="user:other-user",
            metadata={
                "context_domain": "user",
                "user_id": "user-1",
                "project_id": None,
                "category": "profile",
                "sensitive": False,
            },
        )
        self.store.save(inconsistent)
        self.assertEqual(self.memory.search("mal rattaché", user_id="user-1"), [])
        self.assertEqual(self.memory.list_items(user_id="user-1"), [])

    def test_update_rejects_project_scope_change(self) -> None:
        original = self.memory.remember(
            UserContextItem("Contexte projet", UserContextCategory.PROJECT, "user-1", project_id="p1")
        )
        with self.assertRaises(PermissionError):
            self.memory.update(
                original.id,
                UserContextItem("Contexte déplacé", UserContextCategory.PROJECT, "user-1", project_id="p2"),
                user_id="user-1",
            )

    def test_export_includes_inactive_entries_but_excludes_sensitive_by_default(self) -> None:
        global_item = self.memory.remember(
            UserContextItem("Profil global", UserContextCategory.PROFILE, "user-1")
        )
        project_one = self.memory.remember(
            UserContextItem("Projet un", UserContextCategory.PROJECT, "user-1", project_id="p1")
        )
        project_two = self.memory.remember(
            UserContextItem("Projet deux archivé", UserContextCategory.PROJECT, "user-1", project_id="p2")
        )
        self.memory.remember(
            UserContextItem("Secret privé", UserContextCategory.PROFILE, "user-1", sensitive=True),
            allow_sensitive=True,
        )
        archived = self.store.get(project_two.id)
        assert archived is not None
        archived.metadata["lifecycle_state"] = "archived"
        self.store.save(archived)

        exported = self.memory.export_items(user_id="user-1")
        self.assertEqual(
            {item.content for item in exported},
            {"Profil global", "Projet un", "Projet deux archivé"},
        )
        project_export = self.memory.export_items(user_id="user-1", project_id="p1")
        self.assertEqual({item.content for item in project_export}, {"Profil global", "Projet un"})
        self.assertEqual(global_item.metadata["context_domain"], "user")
        self.assertEqual(project_one.metadata["project_id"], "p1")

    def test_forget_all_removes_all_user_projects_and_inactive_entries_only(self) -> None:
        self.memory.remember(UserContextItem("Profil global", UserContextCategory.PROFILE, "user-1"))
        project_one = self.memory.remember(
            UserContextItem("Projet un", UserContextCategory.PROJECT, "user-1", project_id="p1")
        )
        archived = self.memory.remember(
            UserContextItem("Projet archivé", UserContextCategory.PROJECT, "user-1", project_id="p2")
        )
        self.memory.remember(UserContextItem("Autre utilisateur", UserContextCategory.PROFILE, "user-2"))
        stored = self.store.get(archived.id)
        assert stored is not None
        stored.metadata["lifecycle_state"] = "archived"
        self.store.save(stored)

        deleted = self.memory.forget_all(user_id="user-1")

        self.assertEqual(deleted, 3)
        self.assertIsNone(self.store.get(project_one.id))
        self.assertIsNone(self.store.get(archived.id))
        self.assertEqual(
            [memory.content for memory in self.store.list_by_metadata("user_id", "user-2")],
            ["Autre utilisateur"],
        )

    def test_forget_all_does_not_delete_operational_memory(self) -> None:
        self.memory.remember(UserContextItem("User context", UserContextCategory.PROFILE, "user-1"))
        operational = Memory(
            id="operational-memory",
            content="Operational data",
            memory_type=MemoryType.LONG_TERM,
            scope="user:user-1",
            metadata={"user_id": "user-1", "source": "operational"},
        )
        self.store.save(operational)

        self.assertEqual(self.memory.forget_all(user_id="user-1"), 1)
        self.assertIsNotNone(self.store.get("operational-memory"))

    def test_forget_all_project_scope_preserves_global_and_other_projects(self) -> None:
        self.memory.remember(UserContextItem("Profil global", UserContextCategory.PROFILE, "user-1"))
        project_one = self.memory.remember(
            UserContextItem("Projet un", UserContextCategory.PROJECT, "user-1", project_id="p1")
        )
        project_two = self.memory.remember(
            UserContextItem("Projet deux", UserContextCategory.PROJECT, "user-1", project_id="p2")
        )

        self.assertEqual(self.memory.forget_all(user_id="user-1", project_id="p1"), 1)
        self.assertIsNotNone(self.store.get(project_two.id))
        self.assertEqual(
            {item.content for item in self.memory.export_items(user_id="user-1")},
            {"Profil global", "Projet deux"},
        )
        self.assertIsNone(self.store.get(project_one.id))

    def test_user_and_project_identifiers_cannot_inject_scope_delimiters(self) -> None:
        with self.assertRaises(ValueError):
            self.memory.remember(
                UserContextItem(
                    "Ambiguous global profile",
                    UserContextCategory.PROFILE,
                    "alice:project:finance",
                )
            )
        with self.assertRaises(ValueError):
            self.memory.remember(
                UserContextItem(
                    "Ambiguous project profile",
                    UserContextCategory.PROJECT,
                    "alice",
                    project_id="finance:archive",
                )
            )

    def test_context_is_bounded(self) -> None:
        self.memory.remember(UserContextItem("A" * 100, UserContextCategory.PROFILE, "user-1"))
        self.assertLessEqual(len(self.memory.build_context("A", user_id="user-1", max_characters=20)), 20)


if __name__ == "__main__":
    unittest.main()
