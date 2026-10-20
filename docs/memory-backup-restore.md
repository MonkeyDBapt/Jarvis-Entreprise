# Sauvegarde et restauration de la base locale

Le CLI utilise uniquement la bibliothèque SQLite de Python. Il ne télécharge aucun outil et ne dépend d'aucun service externe.

## Sauvegarde

Depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m jarvis.memory.backup_cli backup
```

La sauvegarde par défaut est créée dans le dossier de données JARVIS, sous `backups/`, avec un nom horodaté. Le fichier est copié par l'API de sauvegarde SQLite, puis vérifié avec `PRAGMA integrity_check` et la présence de la table `memories`. Une sauvegarde existante n'est jamais écrasée sans `--overwrite`.

Pour choisir le chemin de sortie :

```powershell
.\.venv\Scripts\python.exe -m jarvis.memory.backup_cli backup --output D:\\JARVIS-Backups\\memory.sqlite3
```

Si la base active est à un autre endroit, ajoute `--database CHEMIN` **avant** le sous-ordre `backup`.

## Restauration

**Arrête JARVIS avant la restauration.** Les connexions SQLite actives peuvent empêcher le remplacement sous Windows ou continuer à utiliser l'ancienne base. La restauration exige `--confirm` et crée automatiquement une sauvegarde pré-restauration de la base actuelle avant de la remplacer.

```powershell
.\.venv\Scripts\python.exe -m jarvis.memory.backup_cli restore --input .data\\backups\\memory-AAAA...sqlite3 --confirm
```

La sauvegarde source est vérifiée avant toute modification. Si une base actuelle existe, sa copie de secours est placée dans `backups/pre-restore-...`. Si le remplacement échoue, la copie de secours reste disponible.

## Données incluses et limites

- La sauvegarde contient **toute la base SQLite** : mémoire utilisateur, mémoire opérationnelle, sessions ou autres données stockées dans cette base, y compris d'éventuelles entrées sensibles.
- Protège les fichiers de sauvegarde comme des données privées ; sous les systèmes compatibles, les permissions du fichier sont restreintes.
- La vérification d'intégrité confirme la cohérence SQLite et la présence de la table principale ; elle ne garantit pas la compatibilité entre toutes les versions futures du schéma.
- Teste d'abord la restauration sur une copie. Ne restaure pas une base active pendant que JARVIS tourne.
