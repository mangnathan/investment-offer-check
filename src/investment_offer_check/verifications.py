"""Vérifications par le code de chaque entité extraite d'un document, sans aucun appel réseau.

Les sources (liste noire du jour, acteurs autorisés et leurs domaines officiels, dates de
création des domaines, numéros d'agrément) sont chargées à part : depuis les données collectées
pour un usage réel, depuis le registre fictif pour le jeu public. Chaque constat est daté et
sourcé ; aucun ne porte de qualificatif.

Règles de ressemblance (réglées sur la mise au point, gelées avant le test) :
- la marque d'un acteur autorisé figure dans le nom du domaine, qui n'est pas le sien ;
- le nom du domaine est celui d'un domaine officiel, avec une autre extension, ou en diffère d'au
  plus 2 caractères ;
- le nom de l'entité est celui d'un acteur autorisé, mais son domaine n'est pas officiel.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from investment_offer_check.extraction_llm import EntiteExtraite
from investment_offer_check.noms import NomInvalideError, liste_des_suffixes
from investment_offer_check.plateformes import Genre, identifier

DISTANCE_MAX = 2
LONGUEUR_MIN_DISTANCE = 6  # en dessous, deux noms courts diffèrent trop souvent de peu
LONGUEUR_MIN_MARQUE = 5  # une marque plus courte (axa, ing) n'est cherchée que comme mot entier
JOURS_DOMAINE_RECENT = 365


class Signal(StrEnum):
    LISTE_NOIRE = "inscrit sur la liste noire"
    RESSEMBLANCE = "ressemble à un acteur autorisé"
    NOM_EMPRUNTE = "nom d'un acteur autorisé sur un domaine qui n'est pas le sien"
    AGREMENT_EMPRUNTE = "numéro d'agrément d'un autre acteur"
    AGREMENT_INCONNU = "numéro d'agrément introuvable"
    DOMAINE_RECENT = "domaine récent"


@dataclass(frozen=True)
class AutoriseRef:
    nom: str
    type: str
    domaines: tuple[str, ...]
    marques: tuple[str, ...]
    agrements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Sources:
    date_analyse: dt.date
    liste_noire: dict[str, dt.date]  # domaine enregistrable → date d'inscription
    source_liste_noire: str
    autorises: tuple[AutoriseRef, ...]
    source_autorises: str
    creation: dict[str, dt.date] = field(default_factory=dict)  # domaine → date de création
    source_creation: str = ""
    # Premier certificat connu, pour un domaine dont le registre ne publie pas la date de
    # création ; la fiche le présente comme tel.
    premier_certificat: dict[str, dt.date] = field(default_factory=dict)
    source_certificat: str = ""
    # Noms d'acteurs autorisés, avec leur source, pour le niveau 1 : personnes morales de REGAFI
    # et entités des listes de l'AMF, qu'elles aient un site ou non.
    noms_registres: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Constat:
    texte: str
    source: str
    signal: Signal | None = None


@dataclass
class EntiteVerifiee:
    nom: str
    role: str
    constats: list[Constat] = field(default_factory=list)

    @property
    def signaux(self) -> set[Signal]:
        return {c.signal for c in self.constats if c.signal is not None}


def aplatir(texte: str) -> str:
    """Nom réduit à ses lettres et chiffres, sans accents ni majuscules, pour comparer deux noms."""
    sans_accent = "".join(
        c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9]", "", sans_accent.lower())


def etiquette(domaine: str) -> str:
    """Partie du domaine propre à son titulaire : « banque-fictive » pour banque-fictive.co.uk."""
    try:
        suffixe = liste_des_suffixes().suffixe_public(domaine)
    except NomInvalideError:  # pragma: no cover - domaine déjà normalisé
        return domaine
    return domaine[: -len(suffixe) - 1] if domaine.endswith("." + suffixe) else domaine


def distance(a: str, b: str) -> int:
    """Nombre de caractères à changer, ajouter ou retirer pour passer de a à b."""
    precedente = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        courante = [i]
        for j, cb in enumerate(b, start=1):
            courante.append(
                min(precedente[j] + 1, courante[j - 1] + 1, precedente[j - 1] + (ca != cb))
            )
        precedente = courante
    return precedente[-1]


def _domaines_officiels(sources: Sources) -> dict[str, AutoriseRef]:
    return {d: a for a in sources.autorises for d in a.domaines}


def verifier_domaine(domaine_brut: str, sources: Sources) -> list[Constat]:
    try:
        identite = identifier(domaine_brut)
    except NomInvalideError as erreur:
        return [Constat(f"adresse « {domaine_brut} » illisible ({erreur.motif})", "normalisation")]
    if identite.genre is not Genre.DOMAINE:
        return [
            Constat(
                f"{identite.nom} : page sur une plateforme partagée ({identite.genre})",
                "liste des plateformes",
            )
        ]
    domaine = identite.nom
    constats: list[Constat] = []
    officiels = _domaines_officiels(sources)
    if domaine in sources.liste_noire:
        date = sources.liste_noire[domaine]
        constats.append(
            Constat(
                f"{domaine} est inscrit sur la liste noire de l'AMF depuis le {date:%d/%m/%Y}",
                sources.source_liste_noire,
                Signal.LISTE_NOIRE,
            )
        )
    if domaine in officiels:
        acteur = officiels[domaine]
        constats.append(
            Constat(
                f"{domaine} est le domaine officiel de {acteur.nom} ({acteur.type})",
                sources.source_autorises,
            )
        )
    else:
        constats += [
            Constat(raison, sources.source_autorises, Signal.RESSEMBLANCE)
            for _, raison in ressemblances(domaine, sources.autorises)
        ]
    if domaine in sources.creation:
        date = sources.creation[domaine]
        constats.append(
            _anciennete(
                f"{domaine} a été créé le {date:%d/%m/%Y}", date, sources, sources.source_creation
            )
        )
    elif domaine in sources.premier_certificat:
        date = sources.premier_certificat[domaine]
        constats.append(
            _anciennete(
                f"{domaine} n'a pas de date de création publiée ; "
                f"son premier certificat connu date du {date:%d/%m/%Y}",
                date,
                sources,
                sources.source_certificat,
            )
        )
    return constats


def _anciennete(debut: str, date: dt.date, sources: Sources, source: str) -> Constat:
    jours = (sources.date_analyse - date).days
    signal = Signal.DOMAINE_RECENT if 0 <= jours <= JOURS_DOMAINE_RECENT else None
    return Constat(f"{debut}, {jours} jours avant l'analyse", source, signal)


def ressemblances(domaine: str, autorises: Iterable[AutoriseRef]) -> list[tuple[AutoriseRef, str]]:
    """Acteurs auxquels ressemble un domaine qui n'est officiel pour aucun d'eux, avec la raison."""
    libelle = etiquette(domaine)
    plate = aplatir(libelle)
    mots = set(re.split(r"[^a-z0-9]+", libelle))
    trouves = []
    for acteur in autorises:
        for marque in acteur.marques:
            contient = marque in plate if len(marque) >= LONGUEUR_MIN_MARQUE else marque in mots
            if contient:
                raison = (
                    f"{domaine} contient la marque de {acteur.nom} "
                    "sans être un de ses domaines officiels "
                    f"({', '.join(acteur.domaines)})"
                )
                trouves.append((acteur, raison))
                break
        else:
            for officiel in acteur.domaines:
                cible = aplatir(etiquette(officiel))
                if plate == cible and domaine != officiel:
                    raison = (
                        f"{domaine} a le même nom que le domaine officiel "
                        f"de {acteur.nom} ({officiel}), avec une autre extension"
                    )
                    trouves.append((acteur, raison))
                    break
                if (
                    len(cible) >= LONGUEUR_MIN_DISTANCE
                    and 0 < (n := distance(plate, cible)) <= DISTANCE_MAX
                ):
                    raison = (
                        f"{domaine} diffère de {n} caractère(s) du domaine officiel "
                        f"de {acteur.nom} ({officiel})"
                    )
                    trouves.append((acteur, raison))
                    break
    return trouves


def titulaire_agrement(numero: str, sources: Sources) -> AutoriseRef | None:
    """Premier acteur autorisé qui porte ce numéro d'agrément, s'il y en a un."""
    return next((a for a in sources.autorises if numero in a.agrements), None)


def verifier_entite(
    entite: EntiteExtraite, sources: Sources, agrements_cites_au_regulateur: tuple[str, ...] = ()
) -> EntiteVerifiee:
    """Vérifie une entité. Un régulateur n'a pas de numéro d'agrément : un numéro que le document
    rattache à un régulateur (« enregistrée auprès de l'AMF sous le numéro … ») est vérifié pour
    l'entité qui sollicite, qui s'en réclame."""
    verifiee = EntiteVerifiee(entite.nom, entite.role)
    domaines = list(dict.fromkeys(entite.domaines + entite.courriels))
    officiels = _domaines_officiels(sources)
    # Un même domaine cité comme site et comme adresse n'est vérifié qu'une fois.
    normalises: dict[str, str] = {}
    for domaine in domaines:
        try:
            normalises.setdefault(identifier(domaine).nom, domaine)
        except NomInvalideError:
            normalises.setdefault(domaine, domaine)
    for domaine in normalises.values():
        verifiee.constats += verifier_domaine(domaine, sources)
    if entite.role == "régulateur cité":
        return verifiee
    for acteur in sources.autorises:
        if (
            aplatir(acteur.nom) == aplatir(entite.nom)
            and domaines
            and not set(normalises) & set(acteur.domaines)
        ):
            verifiee.constats.append(
                Constat(
                    f"le nom « {entite.nom} » est celui de {acteur.nom}, "
                    "mais aucun domaine cité n'est le sien "
                    f"({', '.join(acteur.domaines)})",
                    sources.source_autorises,
                    Signal.NOM_EMPRUNTE,
                )
            )
    titulaires = {officiels[d].nom for d in normalises if d in officiels}
    numeros = [(n, "") for n in entite.agrements] + [
        (n, ", présenté comme un enregistrement auprès d'un régulateur,")
        for n in agrements_cites_au_regulateur
    ]
    for numero, precision in numeros:
        titulaire = titulaire_agrement(numero, sources)
        if titulaire is None:
            verifiee.constats.append(
                Constat(
                    f"le numéro « {numero} »{precision} ne figure dans aucun registre consulté",
                    sources.source_autorises,
                    Signal.AGREMENT_INCONNU,
                )
            )
        elif titulaire.nom not in titulaires and aplatir(titulaire.nom) != aplatir(entite.nom):
            verifiee.constats.append(
                Constat(
                    f"le numéro « {numero} » est celui de {titulaire.nom}",
                    sources.source_autorises,
                    Signal.AGREMENT_EMPRUNTE,
                )
            )
    return verifiee
