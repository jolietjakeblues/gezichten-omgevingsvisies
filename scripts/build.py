"""Bouwt de demo 'Gezichten en omgevingsvisies in Overijssel en Gelderland'.

Stappen:
  1. Rijksbeschermde gezichten ophalen uit de linked data van de RCE (SPARQL).
  2. Gemeentegrenzen ophalen bij PDOK en de gezichten per gemeente indelen.
  3. Per gemeente de bekendmakingen over de omgevingsvisie ophalen (SRU van
     officielebekendmakingen.nl) en indelen als voorbereiding, ontwerp of vastgesteld.
  4. Omgevingsvisies en ontwerpen ophalen uit het DSO, en structuurvisies uit
     Ruimtelijke Plannen. Beide vragen een API-sleutel in een omgevingsvariabele:
     DSO_API_KEY en RP_API_KEY. Zonder sleutel wordt de bron overgeslagen.
  5. Per gemeente een status afleiden en alles wegschrijven naar public/.

Gebruik:  python scripts/build.py            (gebruikt de cache als die er is)
          python scripts/build.py --vers      (haalt alles opnieuw op)
"""
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

from pyproj import Transformer
from shapely import wkt as shapely_wkt
from shapely import set_precision as shapely_set_precision
from shapely.geometry import box, mapping, shape
from shapely.ops import transform, unary_union

# ---------------------------------------------------------------- instellingen
sys.path.insert(0, str(Path(__file__).resolve().parent))
from instellingen import CREATOR, EXTRA, LANDELIJK, OMGEVING, ONTWIKKELING, PROVINCIES, RECENT_JAREN  # noqa: E402

PEILDATUM = date.today()

SPARQL = "https://api.linkeddata.cultureelerfgoed.nl/datasets/rce/cho/sparql"
WFS = ("https://service.pdok.nl/kadaster/bestuurlijkegebieden/wfs/v1_0?service=WFS&version=2.0.0"
       "&request=GetFeature&typeName=bestuurlijkegebieden:Gemeentegebied"
       "&outputFormat=application/json&srsName=EPSG:4326")
SRU = "https://repository.overheid.nl/sru"
REPO = "https://repository.overheid.nl/frbr/officielepublicaties"
DSO = "https://service.omgevingswet.overheid.nl/publiek/omgevingsdocumenten/api/presenteren/v8"
DSO_OMGEVINGSVISIE = "/join/id/stop/regelingtype_006"
DSO_GEO = "https://service.omgevingswet.overheid.nl/publiek/omgevingsdocumenten/api/geometrieopvragen/v1"
RD = "http://www.opengis.net/def/crs/EPSG/0/28992"
RP = "https://ruimte.omgevingswet.overheid.nl/ruimtelijke-plannen/api/opvragen/v4"

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
INVOER = ROOT / "invoer"
PUBLIC = ROOT / "public"
DATA = PUBLIC / "data"
VERS = "--vers" in sys.argv
UA = {"User-Agent": "gezichten-omgevingsvisies-demo"}


# ---------------------------------------------------------------- hulpfuncties
def http(url, data=None, headers=None, bereik=None):
    h = dict(UA, **(headers or {}))
    if bereik:
        h["Range"] = "bytes=0-%d" % bereik
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=120) as r:
        return r.read().decode("utf-8", "replace")


def cached(naam, maak):
    """Geeft de inhoud van cache/<naam> of maakt die met maak()."""
    pad = CACHE / naam
    if pad.exists() and not VERS:
        return json.loads(pad.read_text(encoding="utf-8"))
    waarde = maak()
    if waarde is None:  # mislukt: niet bewaren, volgende run opnieuw proberen
        return None
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(json.dumps(waarde, ensure_ascii=False), encoding="utf-8")
    return waarde


def sleutel(naam):
    """Leest een API-sleutel uit de omgevingsvariabelen. De sleutel wordt nergens opgeslagen.

    Op Windows wordt ook de gebruikersvariabele uit het register gelezen, zodat een
    net ingestelde sleutel werkt zonder het programma opnieuw te starten.
    """
    waarde = os.environ.get(naam)
    if not waarde and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                waarde = winreg.QueryValueEx(k, naam)[0]
        except OSError:
            waarde = None
    return waarde or None


def api(url, sleutelnaam, body=None):
    headers = {"X-Api-Key": sleutel(sleutelnaam), "Accept": "application/hal+json, application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    for poging in range(4):
        try:
            return json.loads(http(url, data=data, headers=headers))
        except urllib.error.HTTPError as fout:  # tijdelijke storing: even wachten en opnieuw
            if fout.code not in (429, 500, 502, 503, 504) or poging == 3:
                raise
            time.sleep(2 * (poging + 1))


# ---------------------------------------------------------------- 1. gezichten
def haal_gezichten():
    query = """
PREFIX ceo: <https://linkeddata.cultureelerfgoed.nl/def/ceo#>
PREFIX geo: <http://www.opengis.net/ont/geosparql#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?g ?nr ?naam ?status ?wkt ?url WHERE {
  GRAPH <https://linkeddata.cultureelerfgoed.nl/graph/instanties-rce> {
    ?g a ceo:Gezicht ; ceo:gezichtsnummer ?nr ;
       ceo:heeftGeometrie/geo:asWKT ?wkt ;
       ceo:heeftGezichtsstatus/skos:prefLabel ?status ;
       ceo:heeftNaam ?n .
    ?n ceo:naam ?naam ; ceo:huidigeNaam true ; ceo:formeelStandpunt true .
  }
  OPTIONAL { GRAPH <https://linkeddata.cultureelerfgoed.nl/graph/gezicht_hvdl> { ?g ceo:wordtGetoondOp ?url } }
}"""
    tekst = http(SPARQL, data=urllib.parse.urlencode({"query": query}).encode(),
                 headers={"Accept": "application/sparql-results+json"})
    rijen = {}
    for b in json.loads(tekst)["results"]["bindings"]:
        v = {k: x["value"] for k, x in b.items()}
        rijen[v["g"]] = v
    return list(rijen.values())


# ---------------------------------------------------------------- 2. gemeenten
def haal_gemeenten():
    return json.loads(http(WFS))["features"]


def deel_in(gezichten, gemeenten):
    """Voegt aan elk gezicht de gemeenten toe waarin het ligt (minstens 2% van het oppervlak)."""
    vormen = [(f["properties"]["naam"], shape(f["geometry"])) for f in gemeenten]
    gekozen = []
    for g in gezichten:
        s = shapely_wkt.loads(g["wkt"])
        if not s.is_valid:
            s = s.buffer(0)
        treffers = [(s.intersection(v).area / s.area, n) for n, v in vormen if v.intersects(s)]
        treffers = sorted((t for t in treffers if t[0] > 0.02), reverse=True)
        if treffers:
            gekozen.append(dict(g, gemeenten=[n for _, n in treffers], vorm=s))
    return gekozen


# ---------------------------------------------------------------- 3. bekendmakingen
NS_SRU = "{http://docs.oasis-open.org/ns/search-ws/sruResponse}"
NS_DC = "{http://purl.org/dc/terms/}"
NS_OW = "{http://standaarden.overheid.nl/wetgeving/}"


def zoek_bekendmakingen(gemeente):
    """Zoekt op de gemeentenaam en, als dat niets geeft, op varianten zonder punten of haakjes."""
    varianten = [CREATOR[gemeente]] if gemeente in CREATOR else list(dict.fromkeys(
        [gemeente, gemeente.replace(".", ""), re.sub(r"\s*\(.*?\)", "", gemeente)]))
    for variant in varianten:
        gevonden = zoek_op_uitgever(variant)
        if gevonden:
            break
    time.sleep(0.2)
    return gevonden + EXTRA.get(gemeente, [])


def zoek_op_uitgever(uitgever):
    cql = ('c.product-area=="officielepublicaties" AND dt.title all "omgevingsvisie" '
           'AND dt.creator=="%s"' % uitgever.replace('"', ""))
    gevonden, start = [], 1
    while True:
        url = SRU + "?" + urllib.parse.urlencode({
            "operation": "searchRetrieve", "version": "2.0", "maximumRecords": "200",
            "startRecord": str(start), "recordSchema": "gzd", "query": cql})
        x = ET.fromstring(http(url))
        totaal = int(x.find(NS_SRU + "numberOfRecords").text or 0)
        records = x.findall(".//" + NS_SRU + "record")
        for r in records:
            def dc(tag):
                e = r.find(".//" + NS_DC + tag)
                return e.text if e is not None else None

            def ow(tag):
                e = r.find(".//" + NS_OW + tag)
                return e.text if e is not None else None
            gevonden.append({"id": dc("identifier"), "titel": dc("title") or "",
                             "datum": dc("date") or dc("available") or dc("modified"),
                             "blad": ow("publicatienaam"), "regeling": ow("betreftRegeling")})
        start += len(records)
        if start > totaal or not records:
            break
    return gevonden


def classificeer(pub):
    """Bepaalt de soort bekendmaking. Geeft (soort, afgeleid) terug.

    Volgorde: proceduretype in de publicatie (STOP), dan de titel, dan de lopende
    tekst van een gewone kennisgeving, dan de koppeling met een regeling.
    'afgeleid' is True als de soort niet uit proceduretype of titel komt.
    """
    titel = pub["titel"].lower()
    collectie, jaar = pub["id"].split("-")[:2]
    kop = ""
    if not re.search(r"ontwerp|vastgest|vaststelling|reikwijdte|nrd|voornemen", titel) or (
            collectie == "gmb" and pub["datum"] >= "2024"):
        try:
            kop = http(f"{REPO}/{collectie}/{jaar}/{pub['id']}/1/xml/{pub['id']}.xml", bereik=80000)
        except Exception as fout:  # publicatie niet leesbaar: val terug op de titel
            print("  niet gelezen:", pub["id"], fout)
        time.sleep(0.15)

    m = re.search(r"proceduretype_(ontwerp|definitief)", kop)
    if m:
        return ("ontwerp" if m.group(1) == "ontwerp" else "vastgesteld"), False
    if re.search(r"reikwijdte|nrd|voornemen|mee te denken", titel):
        return "voorbereiding", False
    if re.search(r"ontwerp|ter inzage|terinzage|inspraak", titel):
        return "ontwerp", False
    if re.search(r"vastgest|vaststelling", titel):
        return "vastgesteld", False

    tekst = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", kop)).lower()[:6000]
    if tekst and "/join/id" not in tekst and "/tooi/" not in tekst:  # gewone kennisgeving
        o = len(re.findall(r"ontwerp", tekst))
        v = len(re.findall(r"vastgesteld|vaststelling|vast te stellen|stelt vast|heeft besloten", tekst))
        if v and not o:
            return "vastgesteld", True
        if o and not v:
            return "ontwerp", True
        if o and v:
            ontwerp = (re.search(r"ontwerp[^.]{0,120}(ter inzage|zienswijze)", tekst)
                       and not re.search(r"vastgesteld", tekst[:1500]))
            return ("ontwerp" if ontwerp else "vastgesteld"), True
    if pub.get("regeling"):  # er hoort een geconsolideerde regeling bij: het besluit is genomen
        return "vastgesteld", True
    return "onduidelijk", False


def bekendmakingen_van(naam):
    pubs = zoek_bekendmakingen(naam)
    for p in pubs:
        p["soort"], p["afgeleid"] = classificeer(p)
    print(f"  {naam}: {len(pubs)} bekendmakingen")
    return pubs


# ---------------------------------------------------------------- 4. DSO en Ruimtelijke Plannen
def haal_dso(codes):
    """Omgevingsvisies en ontwerp-omgevingsvisies uit het DSO, per gemeentenaam.

    codes: {"gm0150": "Deventer", ...}
    """
    def alles(pad, body, veld):
        uit, pagina = [], 1
        while True:
            j = api(f"{DSO}{pad}?page={pagina}&size=200", "DSO_API_KEY", body)
            uit += j.get("_embedded", {}).get(veld, [])
            if pagina >= j["page"]["totalPages"]:
                return uit
            pagina += 1

    uit = {naam: {"regelingen": [], "ontwerpen": []} for naam in codes.values()}
    lijst = list(codes)
    blokken = [lijst[i:i + 40] for i in range(0, len(lijst), 40)]
    for r in (x for blok in blokken for x in alles("/regelingen/_zoek", {"bevoegdGezag": blok}, "regelingen")):
        if r["type"]["code"] != DSO_OMGEVINGSVISIE:
            continue
        reg = r["geregistreerdMet"]
        sinds = gewijzigd = reg["beginGeldigheid"]
        if reg.get("versie", 1) > 1:  # eerdere versies opzoeken voor de eerste datum
            uri = r["identificatie"].replace("/", "_")
            j = api(f"{DSO}/regelingen/{uri}/voorkomens?size=200", "DSO_API_KEY")
            data = [v["geregistreerdMet"]["beginGeldigheid"]
                    for lijst in j.get("_embedded", {}).values() for v in lijst]
            sinds = min(data + [sinds])
        uit[codes[r["aangeleverdDoorEen"]["code"]]]["regelingen"].append({
            "id": r["identificatie"], "titel": r["officieleTitel"].strip(), "sinds": sinds,
            "gewijzigd": gewijzigd if gewijzigd != sinds else None, "versie": reg.get("versie", 1)})
    for r in (x for blok in blokken for x in alles(
            "/ontwerpregelingen/_zoek", {"bevoegdGezag": blok, "typeRegeling": [DSO_OMGEVINGSVISIE]},
            "ontwerpregelingen")):
        verloop = r.get("procedureverloop", {})
        stap = {s["soortStap"].get("waarde"): s.get("voltooidOp") for s in verloop.get("procedurestappen", [])}
        uit[codes[r["aangeleverdDoorEen"]["code"]]]["ontwerpen"].append({
            "id": r["technischId"], "titel": r["officieleTitel"].strip(),
            "bekend": verloop.get("bekendOp") or r["geregistreerdMet"]["tijdstipRegistratie"][:10],
            "inzage_van": stap.get("Begin inzagetermijn"), "inzage_tot": stap.get("Einde inzagetermijn")})
    for g in uit.values():
        g["regelingen"].sort(key=lambda r: r["sinds"])
        g["ontwerpen"].sort(key=lambda o: o["bekend"])
    return uit


def kies_documenten(dso):
    """Per gemeente de geldende visies en, als die nieuwer is, het laatste ontwerp."""
    docs = []
    for naam, d in dso.items():
        for r in d["regelingen"]:
            docs.append({"gemeente": naam, "id": r["id"].replace("/", "_"), "titel": r["titel"], "ontwerp": False})
        afgerond = max((r["gewijzigd"] or r["sinds"] for r in d["regelingen"]), default="")
        open_ = [o for o in d["ontwerpen"] if o["bekend"] > afgerond]
        if open_:
            docs.append({"gemeente": naam, "id": open_[-1]["id"], "titel": open_[-1]["titel"], "ontwerp": True})
    return docs


def haal_dso_locaties(doc, zoekvakken):
    """Annotaties van een document en de geometrie van gebieden die in een zoekvak vallen.

    zoekvakken: [(minx, miny, maxx, maxy), ...] in RD, een vak per gezicht van de gemeente.
    Geeft {"aanwijzingen": [...], "locaties": {...}, "tekstdelen": [...], "geometrie": {...}}
    of None als het document niet gelezen kon worden.
    """
    pad = (f"/ontwerpregelingen/{doc['id']}/divisieannotaties/renvooi?_extraInfo=boundingBox" if doc["ontwerp"]
           else f"/regelingen/{doc['id']}/divisieannotaties?_expand=true&_extraInfo=boundingBox")
    try:
        j = api(DSO + pad, "DSO_API_KEY")
    except Exception as fout:
        print("  annotaties niet gelezen:", doc["gemeente"], doc["titel"], fout)
        return None

    def geldig(lijst):
        return [x for x in lijst if (x.get("_delta") or {}).get("bewerking") != "verwijderen"]
    locaties = {l["identificatie"]: {
        "type": l["locatieType"], "noemer": l.get("noemer"), "refs": l.get("locatieRefs", []),
        "geo": l.get("geometrieIdentificatie"), "bbox": (l.get("_extraInfo") or {}).get("boundingBox")}
        for l in geldig(j.get("locaties", []))}
    geometrie = {}
    for l in locaties.values():
        if not l["geo"] or l["type"] == "Ambtsgebied" or l["geo"] in geometrie:
            continue
        b = l["bbox"]
        if b and not any(b["minX"] <= v[2] and b["maxX"] >= v[0] and b["minY"] <= v[3] and b["maxY"] >= v[1]
                         for v in zoekvakken):
            continue
        try:
            geometrie[l["geo"]] = api(f"{DSO_GEO}/geometrieen/{l['geo']}?crs={RD}", "DSO_API_KEY")
        except Exception as fout:
            print("  geometrie niet gelezen:", l["geo"], fout)
        time.sleep(0.05)
    uit = {
        "aanwijzingen": [{"naam": a.get("naam"), "type": a["type"]["waarde"], "groep": a["groep"]["waarde"],
                          "refs": a.get("locatieRefs", [])} for a in geldig(j.get("gebiedsaanwijzingen", []))],
        "locaties": locaties,
        "tekstdelen": [{"refs": t.get("locatieRefs", []), "aanwijzingen": len(t.get("gebiedsaanwijzingRefs", []))}
                       for t in geldig(j.get("tekstdelen", []))],
        "geometrie": geometrie}
    print(f"  {doc['gemeente']}: {len(uit['aanwijzingen'])} gebiedsaanwijzingen, {len(geometrie)} geometrieen opgehaald")
    return uit


def gebieden_bij_gezichten(doc, ann, eigen_gezichten):
    """Legt de gebieden van een visie naast de gezichten van de gemeente (alles in RD).

    Geeft het documentblok voor de pagina en de rijen voor de CSV.
    """
    loc = ann["locaties"]

    def bladeren(ref, gezien=()):
        l = loc.get(ref)
        if not l or ref in gezien:
            return []
        return [l] + [x for r in l["refs"] for x in bladeren(r, gezien + (ref,))]

    def vorm(refs):
        delen = [shape(ann["geometrie"][l["geo"]]) for r in refs for l in bladeren(r)
                 if l["geo"] in ann["geometrie"] and l["type"] != "Ambtsgebied"]
        delen = [d if d.is_valid else d.buffer(0) for d in delen]
        return unary_union(delen) if delen else None

    def is_ambtsgebied(refs):
        return all(l["type"] == "Ambtsgebied" for r in refs for l in bladeren(r)) if refs else True

    tekst = ann["tekstdelen"]
    blok = {"t": doc["titel"], "id": doc["id"], "o": doc["ontwerp"], "st": {
        "t": len(tekst), "heel": sum(1 for t in tekst if is_ambtsgebied(t["refs"]) and not t["aanwijzingen"]),
        "ga": len(ann["aanwijzingen"]), "gb": sum(1 for l in loc.values() if l["type"] not in ("Ambtsgebied",) and l["geo"])},
        "gez": []}
    rijen = []
    items = [(a, vorm(a["refs"])) for a in ann["aanwijzingen"]]
    # Tekstdelen met een eigen locatie, zonder gebiedsaanwijzing.
    gebruikt = {r for a in ann["aanwijzingen"] for r in a["refs"]}
    los = {r for t in tekst for r in t["refs"] if r not in gebruikt and not is_ambtsgebied([r])}
    items += [({"naam": loc[r]["noemer"] or "(gebied zonder naam)", "type": "locatie bij tekst", "groep": "",
                "refs": [r]}, vorm([r])) for r in sorted(los)]
    blok["st"]["los"] = len(los)
    for g in eigen_gezichten:
        gv = g["rd"]
        vak = box(*gv.buffer(OMGEVING).bounds)
        schaal = (vak.bounds[2] - vak.bounds[0]) / 320

        def pad(s):
            d = ""
            for p in ([s] if s.geom_type == "Polygon" else [x for x in getattr(s, "geoms", []) if x.geom_type == "Polygon"]):
                for ring in [p.exterior, *p.interiors]:
                    d += "M" + "L".join("%.1f,%.1f" % ((x - vak.bounds[0]) / schaal, (vak.bounds[3] - y) / schaal)
                                        for x, y in ring.coords[:-1]) + "Z"
            return d
        lijst = []
        for a, v in items:
            if v is None or v.is_empty:
                continue
            afstand = v.distance(gv)
            if afstand > OMGEVING:
                continue
            aandeel = v.intersection(gv).area / gv.area if v.area else 0
            # De groep 'ontwikkeling landelijke functies' wordt vooral voor groenstructuren gebruikt.
            ontw = bool(ONTWIKKELING.search(f"{a['naam']} {a['groep']}".replace("ontwikkeling landelijke functies", "")))
            item = {"n": a["naam"], "gr": a["groep"], "ty": a["type"], "o": ontw,
                    "pct": round(aandeel * 100), "m": round(afstand), "d": pad(v.intersection(vak).simplify(schaal))}
            lijst.append(item)
            rijen.append({"gemeente": doc["gemeente"], "document": doc["titel"], "ontwerp": "ja" if doc["ontwerp"] else "nee",
                          "gezicht": g["naam"], "gebied": a["naam"], "type": a["type"], "groep": a["groep"],
                          "relatie": "overlapt" if aandeel > 0.005 else f"binnen {OMGEVING} m",
                          "aandeel_van_gezicht_pct": round(aandeel * 100), "afstand_m": round(afstand),
                          "mogelijk_ontwikkeling": "ja" if ontw else "nee"})
        lijst.sort(key=lambda i: (not i["o"], -i["pct"], i["m"]))
        blok["gez"].append({"n": g["naam"], "w": 320, "h": round((vak.bounds[3] - vak.bounds[1]) / schaal, 1),
                            "g": pad(gv.simplify(schaal / 2)), "a": lijst})
    return blok, rijen


def haal_rp(codes):
    """Structuurvisies uit Ruimtelijke Plannen (plannen van voor de Omgevingswet), per gemeentenaam."""
    return {naam: cached(f"rp/{code}.json", lambda: rp_van(code)) or [] for code, naam in codes.items()}


def rp_van(code):
    plannen, pagina = [], 1
    while pagina <= 20:
        j = api(f"{RP}/plannen?planType=structuurvisie&beleidsmatigVerantwoordelijkeOverheid.code="
                f"{code[2:]}&pageSize=100&page={pagina}", "RP_API_KEY")
        deel = j.get("_embedded", {}).get("plannen", [])
        plannen += deel
        if len(deel) < 100:
            break
        pagina += 1
    time.sleep(0.1)
    return sorted(({
        "id": p["id"], "naam": (p.get("naam") or "").strip(),
        "planstatus": p["planstatusInfo"]["planstatus"], "datum": p["planstatusInfo"]["datum"],
        "historisch": bool(p.get("isHistorisch")), "dossierstatus": (p.get("dossier") or {}).get("status")}
        for p in plannen if not p.get("verwijderdOp")), key=lambda p: p["datum"], reverse=True)


# ---------------------------------------------------------------- 5. status en uitvoer
def bepaal_status(pubs, dso, rp, recent_vanaf):
    """Geeft (status, laatste stap, datum vaststelling, latere bekendmaking onduidelijk).

    Vaststelling: staat de visie in het DSO, dan telt de datum waarop die daar is gaan
    gelden. Uitzondering: is er een oudere vaststelling (bekendmaking of Ruimtelijke
    Plannen) en zit er geen ontwerp tussen die datum en de DSO-datum, dan is de bestaande
    visie alleen overgezet naar het DSO en telt de oudere datum.
    Staat de visie niet in het DSO, dan telt de laatste vaststelling uit de bekendmakingen
    of, als die ontbreekt, uit Ruimtelijke Plannen.
    In procedure: er is een ontwerp of voorbereidende stap (bekendmaking of DSO-ontwerp)
    van na de laatste vaststelling of wijziging.
    """
    herkend = [p for p in pubs if p["soort"] != "onduidelijk"]
    vast_pub = max((p["datum"] for p in herkend if p["soort"] == "vastgesteld"), default=None)
    lopend = [(p["datum"], p["soort"], "bekendmaking") for p in herkend if p["soort"] in ("ontwerp", "voorbereiding")]
    regelingen = dso["regelingen"] if dso else []
    lopend += [(o["bekend"], "ontwerp", "DSO") for o in (dso["ontwerpen"] if dso else [])]
    vast_rp = [p["datum"] for p in (rp or []) if "omgevingsvisie" in p["naam"].lower()
               and p["planstatus"] == "vastgesteld" and not p["historisch"]]
    if regelingen:
        vast, bron = max(r["sinds"] for r in regelingen), "DSO"
        afgerond = max([vast_pub or ""] + [r["gewijzigd"] or r["sinds"] for r in regelingen])
        ouder = [(p["datum"], "bekendmaking") for p in herkend if p["soort"] == "vastgesteld"]
        ouder += [(d, "Ruimtelijke Plannen") for d in vast_rp]
        # Een bekendmaking vlak voor de DSO-datum is de publicatie van dezelfde visie.
        grens = (date.fromisoformat(vast) - timedelta(days=30)).isoformat()
        ouder = [o for o in ouder if o[0] < grens and not any(o[0] < l[0] <= vast for l in lopend)]
        if ouder:
            vast, bron = max(ouder)
    elif vast_pub:
        vast, bron, afgerond = vast_pub, "bekendmaking", vast_pub
    elif vast_rp:
        vast, bron, afgerond = max(vast_rp), "Ruimtelijke Plannen", max(vast_rp)
    else:
        vast, bron, afgerond = None, None, ""
    laatste_lopend = max(lopend, default=None)
    if laatste_lopend and laatste_lopend[0] > afgerond:
        status = "procedure"
        laatste = {"d": laatste_lopend[0], "s": laatste_lopend[1], "bron": laatste_lopend[2]}
    elif vast:
        status = "recent" if vast >= recent_vanaf else "eerder"
        laatste = {"d": vast, "s": "vastgesteld", "bron": bron}
    else:
        return "geen", None, None, False
    later = bool(pubs) and pubs[-1]["soort"] == "onduidelijk" and pubs[-1]["datum"] > laatste["d"]
    return status, laatste, vast, later


def ontdubbel(pubs):
    pubs = sorted(pubs, key=lambda p: (p["datum"], p["soort"] == "vastgesteld"))
    gezien, uit = set(), []
    for p in pubs:
        sleutel = (p["datum"], " ".join(p["titel"].split()).lower(), p["soort"])
        if sleutel not in gezien:
            gezien.add(sleutel)
            uit.append(p)
    return uit


MAANDEN = "januari februari maart april mei juni juli augustus september oktober november december".split()


def voluit(d):
    return f"{d.day} {MAANDEN[d.month - 1]} {d.year}"


def lees_signalen():
    """Handmatige signalen uit invoer/handmatige_signalen.csv, per gemeentenaam."""
    pad = INVOER / "handmatige_signalen.csv"
    uit = {}
    if pad.exists():
        with open(pad, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                if r.get("gemeente"):
                    uit.setdefault(r["gemeente"].strip(), []).append({k: (v or "").strip() for k, v in r.items()})
    return uit


def pas_signalen_toe(status, laatste, vast, signalen, recent_vanaf):
    """Een signaal met status en datum gaat voor als het nieuwer is dan de laatste stap."""
    for sig in sorted(signalen, key=lambda x: x["datum"]):
        if not sig["status"] or not sig["datum"] or (laatste and sig["datum"] <= laatste["d"]):
            continue
        laatste = {"d": sig["datum"], "s": sig["status"], "bron": "handmatig signaal"}
        if sig["status"] == "vastgesteld":
            vast = sig["datum"]
            status = "recent" if vast >= recent_vanaf else "eerder"
        else:
            status = "procedure"
    return status, laatste, vast


def schrijf_csv(bestand, rijen):
    if not rijen:
        return
    with open(DATA / bestand, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rijen[0]), delimiter=";")
        w.writeheader()
        w.writerows(rijen)


def main():
    recent = PEILDATUM.replace(year=PEILDATUM.year - RECENT_JAREN)
    recent_vanaf = recent.isoformat()

    print("1. gezichten")
    gezichten = cached("gezichten.json", haal_gezichten)
    print("2. gemeenten")
    gemeenten = cached("gemeenten_nl.json", haal_gemeenten)
    if PROVINCIES:
        gemeenten = [f for f in gemeenten if f["properties"]["ligtInProvincieNaam"] in PROVINCIES]
    gekozen = deel_in(gezichten, gemeenten)
    namen = sorted({n for g in gekozen for n in g["gemeenten"]})
    codes = {f["properties"]["identificatie"].lower(): f["properties"]["naam"]
             for f in gemeenten if f["properties"]["naam"] in namen}
    code_van = {naam: code for code, naam in codes.items()}
    print(f"   {len(gekozen)} gezichten in {len(namen)} gemeenten")

    print("3. bekendmakingen")
    pubs = {naam: cached(f"bekendmakingen/{code_van[naam]}.json", lambda: bekendmakingen_van(naam)) for naam in namen}

    print("4. DSO en Ruimtelijke Plannen")
    dso = cached("dso.json", lambda: haal_dso(codes)) if sleutel("DSO_API_KEY") or (CACHE / "dso.json").exists() else None
    rp = haal_rp(codes) if sleutel("RP_API_KEY") or (CACHE / "rp").exists() else None
    print("   DSO:", "opgehaald" if dso else "overgeslagen, geen DSO_API_KEY",
          "| Ruimtelijke Plannen:", "opgehaald" if rp else "overgeslagen, geen RP_API_KEY")
    signalen = lees_signalen()

    # Kaartlagen: vereenvoudigen in RD (meters), wegschrijven in WGS84 voor de webkaart.
    naar_rd = Transformer.from_crs(4326, 28992, always_xy=True).transform
    naar_wgs = Transformer.from_crs(28992, 4326, always_xy=True).transform
    vormen = [(f["properties"], transform(naar_rd, shape(f["geometry"]))) for f in gemeenten]

    def kaartvorm(rd, tolerantie):
        """GeoJSON-geometrie in WGS84, vereenvoudigd en afgerond op 5 decimalen (ongeveer 1 m)."""
        v = rd.simplify(tolerantie)
        if v.is_empty or not v.is_valid:
            v = rd.buffer(0).simplify(tolerantie)
        return mapping(shapely_set_precision(transform(naar_wgs, v), 0.00001))

    features, kaart_gezichten = [], []
    for g in gekozen:
        g["rd"] = rd = transform(naar_rd, g["vorm"])
        g["ha"] = round(rd.area / 1e4, 1)
        kaart_gezichten.append({"type": "Feature", "geometry": kaartvorm(rd, 3), "properties": {
            "nr": g["nr"], "naam": g["naam"], "gemeenten": g["gemeenten"]}})
        features.append({"type": "Feature", "geometry": mapping(g["vorm"]), "properties": {
            "gezichtsnummer": g["nr"], "naam": g["naam"], "status": g["status"], "hectare": g["ha"],
            "gemeenten": g["gemeenten"], "uri": g["g"], "kennisbank": g.get("url")}})

    docs = kies_documenten(dso) if dso else []
    haal_locaties = bool(docs) and bool(sleutel("DSO_API_KEY") or (CACHE / "dso_locaties").exists())
    if haal_locaties:
        print("   locaties bij", len(docs), "visies en ontwerpen")

    kaart, kaart_gemeenten, rijen_gem, rijen_pub, rijen_dso, rijen_rp, rijen_geb, rijen_ann, rijen_sig = [], [], [], [], [], [], [], [], []
    detailmap = DATA / "gemeente"
    detailmap.mkdir(parents=True, exist_ok=True)
    for oud in detailmap.glob("*.json"):
        oud.unlink()

    for eig, vorm in vormen:
        naam = eig["naam"]
        kaart_gemeenten.append({"type": "Feature", "geometry": kaartvorm(vorm, 40),
                                "properties": {"naam": naam, "code": eig["identificatie"]}})
        if naam not in pubs:
            continue
        rec = {"naam": naam, "prov": eig["ligtInProvincieNaam"], "code": eig["identificatie"]}
        kaart.append(rec)
        lijst = ontdubbel(pubs[naam])
        eigen_dso = dso.get(naam) if dso else None
        eigen_rp = rp.get(naam, []) if rp else None
        eigen_sig = signalen.get(naam, [])
        status, laatste, laatste_vast, later = bepaal_status(lijst, eigen_dso, eigen_rp, recent_vanaf)
        status, laatste, laatste_vast = pas_signalen_toe(status, laatste, laatste_vast, eigen_sig, recent_vanaf)
        eigen = sorted((g for g in gekozen if naam in g["gemeenten"]), key=lambda g: g["naam"])

        detail = {
            "naam": naam, "lastvast": laatste_vast,
            "gez": [{"n": g["naam"], "nr": g["nr"], "ha": g["ha"], "u": g.get("url"), "m": len(g["gemeenten"]) > 1}
                    for g in eigen],
            "pubs": [{"d": p["datum"], "t": " ".join(p["titel"].split()), "s": p["soort"],
                      "u": f"https://zoek.officielebekendmakingen.nl/{p['id']}.html", "b": p["blad"],
                      "a": p["afgeleid"]} for p in lijst],
            "sig": [{"d": x["datum"], "s": x["status"], "t": x["toelichting"], "u": x["bron"],
                     "ok": x.get("gecontroleerd") == "ja"} for x in eigen_sig]}
        for x in eigen_sig:
            rijen_sig.append(x)
        for p in lijst:
            rijen_pub.append({"gemeente": naam, "datum": p["datum"], "soort": p["soort"],
                              "afgeleid": "ja" if p["afgeleid"] else "nee", "titel": " ".join(p["titel"].split()),
                              "blad": p["blad"], "id": p["id"],
                              "url": f"https://zoek.officielebekendmakingen.nl/{p['id']}.html"})
        if eigen_dso is not None:
            detail["dso"] = {
                "r": [{"t": r["titel"], "id": r["id"].replace("/", "_"), "s": r["sinds"],
                       "w": r["gewijzigd"], "v": r["versie"]} for r in eigen_dso["regelingen"]],
                "o": [{"t": o["titel"], "id": o["id"], "b": o["bekend"], "van": o["inzage_van"],
                       "tot": o["inzage_tot"]} for o in eigen_dso["ontwerpen"]]}
            for r in eigen_dso["regelingen"]:
                rijen_dso.append({"gemeente": naam, "soort": "geldende omgevingsvisie", "titel": r["titel"],
                                  "geldig_sinds": r["sinds"], "laatst_gewijzigd": r["gewijzigd"] or "",
                                  "versie": r["versie"], "bekend_op": "", "inzage_van": "", "inzage_tot": "",
                                  "identificatie": r["id"]})
            for o in eigen_dso["ontwerpen"]:
                rijen_dso.append({"gemeente": naam, "soort": "ontwerp", "titel": o["titel"], "geldig_sinds": "",
                                  "laatst_gewijzigd": "", "versie": "", "bekend_op": o["bekend"],
                                  "inzage_van": o["inzage_van"] or "", "inzage_tot": o["inzage_tot"] or "",
                                  "identificatie": o["id"]})
        ontwikkel = 0
        if haal_locaties:
            detail["loc"] = []
            vakken = [g["rd"].buffer(OMGEVING).bounds for g in eigen]
            for doc in (d for d in docs if d["gemeente"] == naam):
                sleutelnaam = hashlib.md5(doc["id"].encode()).hexdigest()
                ann = cached(f"dso_locaties/{sleutelnaam}.json", lambda: haal_dso_locaties(doc, vakken))
                if not ann:
                    continue
                blok, rijen = gebieden_bij_gezichten(doc, ann, eigen)
                detail["loc"].append(blok)
                rijen_geb += rijen
                ontwikkel += sum(1 for r in rijen if r["mogelijk_ontwikkeling"] == "ja")
                rijen_ann.append({"gemeente": naam, "document": doc["titel"],
                                  "ontwerp": "ja" if doc["ontwerp"] else "nee", "tekstdelen": blok["st"]["t"],
                                  "tekstdelen_alleen_hele_gemeente": blok["st"]["heel"],
                                  "gebiedsaanwijzingen": blok["st"]["ga"],
                                  "locaties_bij_tekst": blok["st"]["los"], "gebieden": blok["st"]["gb"],
                                  "gebieden_bij_een_gezicht": len(rijen)})
        if eigen_rp is not None:
            detail["rp"] = [{"n": p["naam"], "id": p["id"], "st": p["planstatus"], "d": p["datum"],
                             "h": p["historisch"]} for p in eigen_rp]
            for p in eigen_rp:
                rijen_rp.append({"gemeente": naam, "naam": p["naam"], "planstatus": p["planstatus"],
                                 "datum": p["datum"], "historisch": "ja" if p["historisch"] else "nee",
                                 "dossierstatus": p["dossierstatus"] or "", "id": p["id"],
                                 "url": f"https://www.ruimtelijkeplannen.nl/view?planidn={p['id']}"})
        (detailmap / f"{rec['code']}.json").write_text(
            json.dumps(detail, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        rec.update(status=status, last=laatste, later=later, o=ontwikkel, sig=len(eigen_sig),
                   gez=[g["naam"] for g in eigen])
        rijen_gem.append({"gemeente": naam, "provincie": rec["prov"], "gemeentecode": rec["code"],
                          "aantal_gezichten": len(eigen), "gezichten": "; ".join(g["naam"] for g in eigen),
                          "status": status, "laatste_stap": laatste["s"] if laatste else "",
                          "datum_laatste_stap": laatste["d"] if laatste else "",
                          "bron_laatste_stap": laatste["bron"] if laatste else "",
                          "datum_vaststelling": laatste_vast or "",
                          "visie_in_dso": ("ja" if eigen_dso["regelingen"] else "nee") if eigen_dso else "onbekend",
                          "ontwerpen_in_dso": len(eigen_dso["ontwerpen"]) if eigen_dso else "",
                          "structuurvisies_ruimtelijke_plannen": len(eigen_rp) if eigen_rp is not None else "",
                          "ontwikkelgebieden_bij_gezicht": ontwikkel,
                          "handmatige_signalen": len(eigen_sig),
                          "latere_bekendmaking_onduidelijk": "ja" if later else "nee"})

    print("5. uitvoer")
    (DATA / "gezichten.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    for bestand, rijen in (("gemeenten.csv", rijen_gem), ("bekendmakingen.csv", rijen_pub),
                           ("omgevingsvisies_dso.csv", rijen_dso), ("structuurvisies_ruimtelijke_plannen.csv", rijen_rp),
                           ("visies_dso_annotaties.csv", rijen_ann), ("visiegebieden_bij_gezichten.csv", rijen_geb),
                           ("handmatige_signalen.csv", rijen_sig)):
        schrijf_csv(bestand, rijen)
    (DATA / "kaart").mkdir(exist_ok=True)
    for bestand, lijst in (("gemeenten.geojson", kaart_gemeenten), ("gezichten.geojson", kaart_gezichten)):
        (DATA / "kaart" / bestand).write_text(json.dumps(
            {"type": "FeatureCollection", "features": lijst}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
    pagina = {"peildatum": PEILDATUM.isoformat(), "recent": recent_vanaf, "g": kaart, "landelijk": LANDELIJK}
    gebied = "Nederland" if not PROVINCIES else " en ".join(PROVINCIES)
    html = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    html = (html.replace("/*DATA*/", json.dumps(pagina, ensure_ascii=False, separators=(",", ":")))
                .replace("{{PEILDATUM}}", voluit(PEILDATUM)).replace("{{RECENT}}", voluit(recent))
                .replace("{{GEBIED}}", gebied).replace("{{N_GEMEENTEN}}", str(len(namen)))
                .replace("{{N_GEZICHTEN}}", str(len(gekozen))).replace("{{N_TOTAAL}}", str(len(gezichten))))
    (PUBLIC / "index.html").write_text(html, encoding="utf-8")

    telling = {}
    for r in rijen_gem:
        telling[r["status"]] = telling.get(r["status"], 0) + 1
    print("   status per gemeente:", telling)
    zonder = [r["gemeente"] for r in rijen_gem if r["status"] == "geen"]
    print("   geen visie gevonden bij:", ", ".join(zonder) or "-")
    print(f"   {len(rijen_ann)} visies met annotaties, {len(rijen_geb)} gebieden bij een gezicht, "
          f"{sum(1 for r in rijen_geb if r['mogelijk_ontwikkeling'] == 'ja')} met ontwikkelterm")


if __name__ == "__main__":
    main()
