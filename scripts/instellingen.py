"""Instellingen voor scripts/build.py. Pas hier aan wat je wilt bijstellen."""
import re

# Welke provincies meedoen. None = heel Nederland. Voorbeeld: ("Overijssel", "Gelderland")
PROVINCIES = None

# 'Recent vastgesteld' = vaststelling binnen dit aantal jaren voor de peildatum.
RECENT_JAREN = 2

# Meters rond een gezicht waarbinnen een gebied uit de visie meetelt.
OMGEVING = 500

# Woorden in naam of groep van een gebied die op een ontwikkeling kunnen wijzen.
ONTWIKKELING = re.compile(
    r"woningbouw|uitbreid|transformatie|ontwikkel|zoek(gebied|zone|richting|locatie)|"
    r"bedrijventerrein|werklocatie|zonne|wind(energie|turbine|molen|park)|verstedelijk|"
    r"inbreid|verdicht|nieuwbouw|hoogbouw|reservering", re.I)

# Naam van de gemeente als uitgever bij officielebekendmakingen.nl, waar die afwijkt
# van de naam bij PDOK. Zonder vermelding probeert het script de naam zelf, dan zonder
# punten tussen haakjes, dan zonder het deel tussen haakjes.
CREATOR = {"Hengelo (O)": "Hengelo"}

# Bekendmakingen zonder 'omgevingsvisie' in de titel, met de hand toegevoegd.
EXTRA = {
    "Epe": [{"id": "gmb-2022-99442", "titel": "Natuurlijk goed leven in Epe",
             "datum": "2022-03-07", "blad": "Gemeenteblad", "regeling": None}],
}

# Landelijke stand ter vergelijking, getoond onder de kaart.
LANDELIJK = {
    "tekst": "Onderzoek in opdracht van IenW telde onder 342 gemeenten 287 vastgestelde visies, "
             "19 ontwerpen, 31 visies in voorbereiding en 5 gemeenten zonder visie.",
    "bron": "https://magazines-ienw.rijksoverheid.nl/actueel/magazines/milieueffectrapportage/2026/04/mer-in-cijfers",
}
