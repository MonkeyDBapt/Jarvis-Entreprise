"""Recognise, without any model, the requests Valko can prepare by itself.

A small local model cannot reliably choose and drive tools. The choice is therefore
made by rules, and the model only writes from what Valko has already gathered.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .files import plain

MAX_REQUEST_CHARACTERS = 400


class Skill(str, Enum):
    WEB = "web"
    NEWS = "news"
    PAGE = "page"
    MAIL = "mail"
    MAIL_SORT = "mail_sort"
    FILE_FIND = "file_find"
    FILE_READ = "file_read"
    FILE_LARGEST = "file_largest"
    FILE_RECENT = "file_recent"
    FILE_SORT = "file_sort"
    BRIEF = "brief"
    APPLY = "apply"
    UNDO = "undo"
    DELETE = "delete"


@dataclass(frozen=True, slots=True)
class Intent:
    skill: Skill
    query: str = ""


_URL = re.compile(r"https?://[^\s<>\"'»)]+", re.IGNORECASE)
_FILE_NAME = re.compile(r"[\w][\w .'()&+-]*?\.(?:pdf|docx|odt|txt|md|csv|xlsx|pptx|rtf|html?|log|json)\b", re.IGNORECASE)
_QUOTED = re.compile(r"[«\"“]\s*([^«»\"“”]{2,120}?)\s*[»\"”]")

_POLITE = r"^(?:(?:ok|bonjour|salut|hello|dis|hey) )?(?:valko |jarvis )?(?:(?:s il te plait|stp|svp|merci de|est ce que tu peux|tu peux|peux tu|pourrais tu|tu pourrais|je veux que tu|je voudrais que tu|j aimerais que tu|il faut que tu|va) )?(?:me |m )?"
_SEARCH = r"(?:cherche[rsz]?|recherche[rsz]?|trouve[rsz]?|retrouve[rsz]?)"
_SORT = r"(?:tri(?:e|es|er|ez)|range[rsz]?|class(?:e|es|er|ez)|organise[rsz]?|nettoie[sz]?|nettoyer|nettoyez|mets de l ordre|fais le tri|fais du tri)"
_MAILS = r"(?:e ?mails|mails|courriels|boite mail|boite de reception|boite e ?mail|messagerie)"
_MAIL = r"(?:e ?mails?|mails?|courriels?)"
_FILES = r"(?:fichiers?|documents?|pdf|photos?|images?|factures?|tableau excel|presentation|videos?)"
_FOLDERS = r"(?:telechargements?|downloads|bureau|documents|images|photos|fichiers|dossiers?|ordinateur|ordi|pc)"
_ONLINE = r"(?:(?:sur|dans|via) )?(?:le |l )?(?:web|internet|net|google|en ligne)"


def _rest(text: str, pattern: str) -> str:
    return " ".join(re.sub(pattern, " ", text).split())


def _web_query(message: str) -> str:
    """Remove the order itself from the words sent to the search engine."""
    text = " ".join(message.split())
    text = re.sub(
        r"(?i)^(?:(?:bonjour|salut|ok|dis|hey)[ ,]+)?(?:valko|jarvis)?[ ,]*(?:s'il te pla[iî]t[ ,]*|stp[ ,]*)?"
        r"(?:(?:est-ce que )?(?:tu peux|peux-tu|pourrais-tu|tu pourrais|je veux que tu|je voudrais que tu|j'aimerais que tu) )?(?:me )?"
        r"(?:fais(?:-moi)?|faire|lance|effectue)? ?(?:une |des )?"
        r"(?:recherches?|cherche[rsz]?|recherche[rsz]?|trouve[rsz]?|regarde[rsz]?|v[ée]rifie[rsz]?|donne|r[ée]sume)?(?:-moi)?\s+", "", text, count=1,
    )
    text = re.sub(r"(?i)\s*\b(?:sur|dans) (?:le |l'|)(?:web|internet|net|google)\b|\ben ligne\b", " ", text)
    text = re.sub(r"(?i)[ ,]*\b(?:et|puis) (?:fais|fait|donne|r[ée]sume|dis|explique|compare|pr[ée]sente|r[ée]dige|[ée]cris)\b.*$", "", text)
    text = re.sub(r"(?i)^(?:(?:web|internet) )?(?:sur|à propos de|a propos de|des infos?(?:rmations)? sur|les infos?(?:rmations)? sur|web|internet|:)\s+", "", text.strip(" ,.?!:"))
    return text.strip(" ,.?!:")[:200]


def recognise(message: str) -> Intent | None:
    """Return what the owner asks Valko to do, or None for an ordinary conversation."""
    text = plain(message)
    if not text or len(message) > MAX_REQUEST_CHARACTERS or "\n" in message.strip():
        return None  # A long or multi-line message brings its own text to work on.
    if re.match(r"(?:comment|pourquoi|explique (?:moi )?comment|c est quoi|qu est ce que?|que veut dire)\b", text):
        return None
    asked = re.sub(_POLITE, "", text, count=1) or text

    if re.match(r"(?:annule|defais|annuler)\b.*\b(?:rangement|tri|classement|deplacements?)\b", asked):
        return Intent(Skill.UNDO)
    if re.match(r"(?:applique|valide|confirme|execute)\b.*\b(?:rangement|tri|classement)\b", asked):
        return Intent(Skill.APPLY)
    if re.search(r"\b(?:point du matin|briefing|point du jour|programme du jour|resume (?:de )?ma journee)\b", asked):
        return Intent(Skill.BRIEF)

    if re.match(r"(?:supprime|efface|vide|jette|detruis)[rsz]?\b", asked) and re.search(
        rf"\b(?:mes|mon|ma|les|le|la|tous|toutes)\b.*\b(?:{_MAILS[3:-1]}|{_FILES[3:-1]}|{_FOLDERS[3:-1]}|corbeille|doublons)\b", asked,
    ):
        return Intent(Skill.DELETE)

    url = _URL.search(message)
    if url and re.search(r"\b(?:resume|lis|lire|analyse|explique|que dit|de quoi parle|traduis|synthese)\b", asked):
        return Intent(Skill.PAGE, url.group(0).rstrip(".,;!?"))

    online = re.search(rf"\b{_ONLINE}\b", asked)
    if online and re.search(r"\b(?:cherche|recherche|recherches|chercher|rechercher|trouve|regarde|verifie|trouver|regarder|verifier|va voir|fais)\b", asked):
        return Intent(Skill.WEB, _web_query(message))

    # Writing or answering a message is an ordinary request to the model.
    writing = re.match(r"(?:ecris|redige|reponds|prepare|envoie|corrige|traduis|reformule|compose|cree|genere|propose)\b", asked)
    if not writing:
        if re.search(rf"\b{_MAILS}\b", asked):
            if re.search(rf"\b{_SORT}\b", asked):
                return Intent(Skill.MAIL_SORT)
            about = re.match(rf"{_SEARCH} .*?\b{_MAIL}\b (?:de |d |du |des |sur |a propos de |concernant )(.+)", asked)
            if about:
                return Intent(Skill.MAIL, about.group(1))
            if re.search(r"\b(?:mes|ma|la|les|nouveaux|derniers|des|de|quels)\b", asked) and re.search(
                r"\b(?:resume[rsz]?|lis|lire|montre|regarde|verifie|liste|affiche|donne|consulte|quoi|quels?|nouveaux|non lus|"
                r"importants?|urgents?|recus?|ai je|j ai|y a t il|il y a|fais|point|synthese|resumer?)\b", asked,
            ):
                return Intent(Skill.MAIL)
        elif about := re.match(rf"{_SEARCH} .*?\b{_MAIL}\b (?:de |d |du |des |sur |a propos de |concernant )(.+)", asked):
            return Intent(Skill.MAIL, about.group(1))
        elif re.search(rf"\bdernier {_MAIL}\b|\bnouveau {_MAIL}\b", asked) and not re.search(r"\b(?:ce|cet|suivant)\b", asked):
            return Intent(Skill.MAIL)

    pasted = re.search(r"\b(?:ce|cet|cette|ces|suivants?|ci dessous|voici)\b", asked)
    if re.search(rf"^{_SORT}\b", asked) and re.search(rf"\b(?:mes|mon|ma|le|les|l|dossier)\b.*\b{_FOLDERS}\b", asked) and not pasted:
        return Intent(Skill.FILE_SORT, asked)
    if re.search(r"\bfichiers?\b", asked) and re.search(r"\b(?:plus (?:gros|lourds?|volumineux)|gros|lourds|prennent (?:le plus )?de (?:la )?place)\b", asked):
        return Intent(Skill.FILE_LARGEST)
    if re.search(r"\b(?:derniers|recents)\b.*\b(?:fichiers|documents|telechargements)\b|\b(?:fichiers|documents|telechargements)\b.*\brecents\b", asked) and not writing:
        return Intent(Skill.FILE_RECENT)

    named = _FILE_NAME.search(message)
    quoted = _QUOTED.search(message)
    reading = re.match(r"(?:resume[rsz]?|fais (?:moi )?(?:un |le )?(?:resume|point)|lis|lire|analyse[rsz]?|explique[rsz]?|de quoi parle|que dit|que contient|ouvre|synthetise)\b", asked)
    if reading and re.search(rf"\b(?:{_FILES[3:-1]})\b", asked) or reading and named:
        if quoted:
            return Intent(Skill.FILE_READ, quoted.group(1))
        if named:
            return Intent(Skill.FILE_READ, _file_words(named.group(0)))
        target = re.search(rf"\b(?:le|la|mon|ma|l|du|au)\b (?:derniere? )?(?:{_FILES[3:-1]})\b(.*)", asked)
        if target and target.group(1).strip() and not pasted:
            return Intent(Skill.FILE_READ, _rest(target.group(0), r"\b(?:le|la|mon|ma|l|du|au|fichier|document|qui s appelle|nomme|intitule)\b"))
    if re.match(rf"(?:{_SEARCH}|ou (?:est|sont|se trouvent?|ai je mis)|montre)\b", asked) and re.search(rf"\b(?:{_FILES[3:-1]})\b", asked) and not pasted:
        if quoted or named:
            return Intent(Skill.FILE_FIND, (quoted.group(1) if quoted else _file_words(named.group(0))))
        return Intent(Skill.FILE_FIND, _rest(asked, rf"^(?:{_SEARCH}|ou (?:est|sont|se trouvent?|ai je mis)|montre)\b|\b(?:moi|mon|ma|mes|le|la|les|l|un|une|des|de|du|d|fichiers?|documents?|qui|parlent?|sur|ordinateur|ordi|pc|dans|s appelle)\b"))

    inside = re.search(r"\b(?:dans|selon|d apres) (?:le|mon|l) (?:fichier|document|pdf) (.+)", asked)
    if inside and not writing and not pasted:
        return Intent(Skill.FILE_READ, quoted.group(1) if quoted else inside.group(1))

    news = re.search(r"\b(?:actualites?|actu|actus|dernieres nouvelles|infos du jour|nouvelles du jour|gros titres)\b", asked)
    if news and not writing and not pasted:
        topic = _rest(asked, r"\b(?:donne|moi|fais|le|la|les|l|un|une|point|resume[rsz]?|sur|actualites?|actus?|dernieres|nouvelles|infos|du|de|d|des|jour|aujourd hui|cherche|recherche|quelles?|sont|est|quoi|gros|titres|en|a|propos|concernant|liste|montre|lis|dis|quelles)\b")
        return Intent(Skill.NEWS, topic)
    if re.match(r"(?:cherche[rz]?|recherche[rz]?|fais (?:moi )?(?:une |des )?recherches?)\b", asked) and not pasted:
        query = _web_query(message)
        return Intent(Skill.WEB, query) if query else None
    if re.search(r"\b(?:meteo|quel temps)\b", asked) and not writing and len(asked.split()) <= 12:
        return Intent(Skill.WEB, _web_query(message))
    return None


def _file_words(name: str) -> str:
    """Drop the words of the order caught before a file name that contains spaces."""
    return re.sub(
        r"(?i)^(?:.*\b(?:fichier|document|pdf|r[ée]sume|lis|analyse|explique|ouvre|trouve|retrouve|cherche)(?:-moi)?\s+)?(?:(?:le|la|mon|ma|les|mes|de|du)\s+)*",
        "", name,
    ) or name


__all__ = ["Intent", "Skill", "recognise"]
