## Registre centralisé des services

Le runtime dispose d'un registre central pour découvrir les services existants, suivre leur disponibilité et contrôler explicitement leur cycle de vie. L'enregistrement ne démarre rien ; les dépendances doivent déjà être disponibles et les services externes comme Hermes restent gérés par leur propre runtime. Voir [docs/service-registry.md](docs/service-registry.md).
