from __future__ import annotations

import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from jarvis.skills.documents import UnreadableDocument, read_document
from jarvis.skills.files import FileLibrary, apply_tidy, check_folder, plan_tidy, undo_tidy
from jarvis.skills.intents import recognise
from jarvis.skills.secret_file import load_secret, save_secret


class _Folder(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def write(self, name: str, text: str = "x", *, age: int = 3_600) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (time.time() - age,) * 2)
        return path


class TidyTests(_Folder):
    def test_only_loose_known_files_move_and_everything_comes_back(self) -> None:
        for name in ("vacances.jpg", "facture EDF.pdf", "film.mp4", "raccourci.lnk", "cours.crdownload", "projet/notes.txt"):
            self.write(name)
        self.write("en cours.pdf", age=5)
        before = sorted(str(path) for path in self.root.rglob("*"))
        moves = plan_tidy(self.root)
        self.assertEqual(
            {move["name"]: move["folder"] for move in moves},
            {"vacances.jpg": "Images", "facture EDF.pdf": "Papiers et factures", "film.mp4": "Vidéos"},
        )
        done, skipped = apply_tidy(self.root, moves)
        self.assertEqual((len(done), skipped), (3, []))
        self.assertTrue((self.root / "Papiers et factures" / "facture EDF.pdf").is_file())
        self.assertEqual(undo_tidy(self.root, done), (3, []))
        self.assertEqual(sorted(str(path) for path in self.root.rglob("*")), before)

    def test_nothing_is_overwritten(self) -> None:
        self.write("photo.jpg", "nouvelle")
        self.write("Images/photo.jpg", "ancienne")
        done, _ = apply_tidy(self.root, plan_tidy(self.root))
        self.assertEqual((self.root / "Images/photo.jpg").read_text(encoding="utf-8"), "ancienne")
        self.assertEqual((self.root / "Images/photo (2).jpg").read_text(encoding="utf-8"), "nouvelle")
        self.write("photo.jpg", "encore une")
        self.assertEqual(undo_tidy(self.root, done), (0, ["photo.jpg"]))
        self.assertEqual((self.root / "photo.jpg").read_text(encoding="utf-8"), "encore une")

    def test_a_file_changed_since_the_plan_stays(self) -> None:
        self.write("photo.jpg")
        moves = plan_tidy(self.root)
        self.write("photo.jpg", "modifiée depuis")
        self.assertEqual(apply_tidy(self.root, moves), ([], ["photo.jpg"]))
        self.assertTrue((self.root / "photo.jpg").is_file())

    def test_a_forged_plan_cannot_leave_the_folder(self) -> None:
        inside = self.root / "ouvert"
        inside.mkdir()
        info = self.write("dehors.txt").stat()
        move = {"name": "../dehors.txt", "folder": "Images", "size": info.st_size, "modified": info.st_mtime_ns}
        self.assertEqual(apply_tidy(inside, [move]), ([], ["../dehors.txt"]))
        move = {"name": "a.txt", "folder": "..", "size": 1, "modified": self.write("ouvert/a.txt").stat().st_mtime_ns}
        self.assertEqual(apply_tidy(inside, [move]), ([], ["a.txt"]))

    def test_too_wide_or_hidden_folders_are_refused(self) -> None:
        (self.root / ".cles").mkdir()
        for value in (self.root.anchor, str(Path.home()), "relatif", str(self.root / "absent"), str(self.root / ".cles"), "", None):
            with self.subTest(value), self.assertRaises(ValueError):
                check_folder(value)

    def test_program_folders_are_refused(self) -> None:
        (self.root / "Programme").mkdir()
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}), self.assertRaisesRegex(ValueError, "système"):
            check_folder(str(self.root / "Programme"))


class LibraryTests(_Folder):
    def test_find_by_name_then_by_content(self) -> None:
        self.write("Facture EDF mars.pdf")
        self.write("divers/lettre.txt", "Bonjour, votre abonnement à la piscine municipale.")
        library = FileLibrary([self.root])
        self.assertEqual([item.path.name for item in library.find("facture edf")], ["Facture EDF mars.pdf"])
        self.assertEqual([item.path.name for item in library.find("piscine")], ["lettre.txt"])
        self.assertEqual(library.find("introuvable"), [])

    def test_reading_stays_in_the_opened_folders(self) -> None:
        secret = self.write("secret.txt")
        (self.root / "ouvert").mkdir()
        with self.assertRaises(PermissionError):
            FileLibrary([self.root / "ouvert"]).read(secret, limit=100)


class DocumentTests(_Folder):
    def test_word_and_excel(self) -> None:
        word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        sheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        with zipfile.ZipFile(self.root / "a.docx", "w") as archive:
            archive.writestr("word/document.xml", (
                f'<w:document xmlns:w="{word}"><w:body><w:p><w:r><w:t>Loyer : </w:t></w:r><w:r><w:t>720 euros</w:t></w:r></w:p>'
                "<w:p><w:r><w:t>Fin</w:t></w:r></w:p></w:body></w:document>"
            ))
        with zipfile.ZipFile(self.root / "a.xlsx", "w") as archive:
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{sheet}"><si><t>Total</t></si></sst>')
            archive.writestr("xl/worksheets/sheet1.xml", (
                f'<worksheet xmlns="{sheet}"><sheetData><row><c t="s"><v>0</v></c><c><v>42</v></c></row></sheetData></worksheet>'
            ))
        self.assertEqual(read_document(self.root / "a.docx").splitlines()[0], "Loyer : 720 euros")
        text = read_document(self.root / "a.xlsx")
        self.assertIn("Total", text)
        self.assertIn("42", text)

    def test_broken_documents_are_said_unreadable(self) -> None:
        for name in ("a.docx", "a.pdf", "a.exe"):
            with self.subTest(name), self.assertRaises(UnreadableDocument):
                read_document(self.write(name, "pas un vrai document"))


class SecretTests(_Folder):
    def test_a_secret_is_kept_and_not_readable_by_others(self) -> None:
        path = self.root / "compte.json"
        save_secret(path, {"password": "motdepasse-é"})
        self.assertEqual(load_secret(path), {"password": "motdepasse-é"})
        self.assertNotIn("motdepasse", path.read_text(encoding="ascii"))
        if os.name == "nt":
            self.assertIn("dpapi", path.read_text(encoding="ascii"))
        else:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.write_text("abîmé", encoding="utf-8")
        self.assertIsNone(load_secret(path))


class IntentTests(unittest.TestCase):
    def test_requests(self) -> None:
        for message, expected in {
            "cherche sur internet les meilleurs vélos électriques et fais-moi un résumé": ("web", "les meilleurs vélos électriques"),
            "quelles sont les actualités du jour ?": ("news", ""),
            "donne-moi l'actualité de l'intelligence artificielle": ("news", "intelligence artificielle"),
            "résume https://fr.wikipedia.org/wiki/Lyon.": ("page", "https://fr.wikipedia.org/wiki/Lyon"),
            "Résume-moi mes e-mails non lus": ("mail", ""),
            "cherche le mail de Marie": ("mail", "marie"),
            "range ma boîte de réception": ("mail_sort", ""),
            "trouve le fichier facture edf": ("file_find", "facture edf"),
            "résume le fichier contrat bail.pdf": ("file_read", "contrat bail.pdf"),
            "quel est le loyer dans le fichier bail appartement ?": ("file_read", "bail appartement"),
            "quels sont mes plus gros fichiers": ("file_largest", ""),
            "trie mes téléchargements": ("file_sort", None),
            "fais mon point du matin": ("brief", ""),
            "applique le rangement": ("apply", ""),
            "annule le dernier tri": ("undo", ""),
            "supprime mes mails": ("delete", ""),
        }.items():
            with self.subTest(message):
                intent = recognise(message)
                self.assertIsNotNone(intent)
                self.assertEqual(intent.skill.value, expected[0])
                if expected[1] is not None:
                    self.assertEqual(intent.query, expected[1])

    def test_ordinary_conversation_is_left_to_the_model(self) -> None:
        for message in (
            "raconte-moi une blague", "écris un mail à mon patron", "comment trier mes mails ?", "résume ce document",
            "résume ce mail : bonjour je", "trouve une idée de cadeau pour ma mère", "organise ma semaine",
            "quelle est la capitale de l'Australie ?", "cherche l'erreur dans ce code : print(", "", "trie mes mails\n" * 2,
        ):
            with self.subTest(message):
                self.assertIsNone(recognise(message))


if __name__ == "__main__":
    unittest.main()
