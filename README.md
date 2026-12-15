# Gezichten en omgevingsvisies

Overzicht bij een vraag van Erfgoed en Ruimte (RCE): in welke gemeenten met een
rijksbeschermd stads- of dorpsgezicht loopt nu een omgevingsvisietraject, en waar
is de visie net vastgesteld? Het doel is een regioadviseur te laten zien waar het
loont om vroeg aan tafel te komen.

De pagina toont een kaart en een tabel van alle Nederlandse gemeenten met minstens
één rijksbeschermd gezicht, op de achtergrondkaart of de luchtfoto van PDOK. Je zoekt
op gemeente of gezicht en filtert op provincie en status. Kies je een gemeente, dan
zoomt de kaart erop in, staan de gezichten als paars vlak met naam op de kaart en
verschijnt het detail naast de kaart. Per gemeente zie je de
gezichten, de bekendmakingen over de omgevingsvisie, de visie en ontwerpen in het
DSO, de oudere structuurvisies en de gebieden uit de visie die bij een gezicht liggen.

## Stand bij de laatste run (peildatum 15 december 2026)

472 gezichten in 189 gemeenten.

| Status | Gemeenten |
|---|---|
| In procedure | 26 |
| Recent vastgesteld (laatste twee jaar) | 66 |
| Eerder vastgesteld | 85 |
| Geen visie gevonden | 12 |

Van de 189 gemeenten hebben er 86 een omgevingsvisie in het DSO. Er staan 74
ontwerp-omgevingsvisies in het DSO en 438 structuurvisies in Ruimtelijke Plannen.

Van 103 visies en lopende ontwerpen zijn de gebieden uit het DSO opgehaald. Bij 70
daarvan hangt een deel van de tekst aan een eigen gebied. In totaal liggen 1.293
gebieden uit een visie op of binnen 500 m van een gezicht. Daarvan hebben er 259 een
ontwikkelterm in de naam of groep, verdeeld over 74 gezichten in 35 gemeenten.

Overijssel en Gelderland, waar de vraag vandaan kwam: 35 gemeenten, waarvan 4 in
procedure (Aalten, Deventer, Nijmegen, Zwolle), 15 recent vastgesteld, 15 eerder
vastgesteld en 1 zonder gevonden visie (Doesburg).

## Mappen

| Pad | Inhoud |
|---|---|
| `public/` | De site. Alleen deze map gaat online. |
| `public/index.html` | De pagina met kaart en tabel. |
| `public/data/gemeente/GMxxxx.json` | Detail per gemeente. De pagina laadt dit bij het aanklikken. |
| `public/data/kaart/` | Kaartlagen voor de pagina: gemeentegrenzen en gezichten, vereenvoudigd (WGS84). |
| `public/vendor/leaflet/` | Leaflet 1.9.4, de kaartbibliotheek. Meegeleverd, dus geen afhankelijkheid van een CDN. |
| `public/data/gemeenten.csv` | Eén regel per gemeente: gezichten, status, laatste stap. |
| `public/data/gezichten.geojson` | De gezichten met volledige begrenzing (WGS84), nummer, naam, oppervlak en gemeente. Om te downloaden. |
| `public/data/bekendmakingen.csv` | Alle gevonden bekendmakingen met soort, datum en link. |
| `public/data/omgevingsvisies_dso.csv` | Geldende omgevingsvisies en ontwerpen uit het DSO, met inzagetermijn. |
| `public/data/structuurvisies_ruimtelijke_plannen.csv` | Structuurvisies uit Ruimtelijke Plannen met status en datum. |
| `public/data/visies_dso_annotaties.csv` | Per visie: aantal tekstdelen, hoeveel alleen aan de hele gemeente hangen, aantal gebieden. |
| `public/data/visiegebieden_bij_gezichten.csv` | Elk gebied uit een visie dat een gezicht overlapt of er binnen 500 m van ligt. |
| `public/data/handmatige_signalen.csv` | Kopie van de signalen die in de pagina staan. |
| `invoer/handmatige_signalen.csv` | Wat je zelf bijhoudt: signalen uit gemeentesites en raadsstukken. |
| `scripts/instellingen.py` | Alles wat je bijstelt: provincies, termijnen, trefwoorden, uitzonderingen. |
| `scripts/build.py` | Haalt de bronnen op, bepaalt de status en schrijft `public/` opnieuw. |
| `scripts/template.html` | Sjabloon van de pagina (opmaak en script). |
| `referentie/` | De statische pagina van Ruben, ter vergelijking. Staat in `.gitignore`. |
| `cache/` | Ruwe antwoorden van de bronnen, één bestand per gemeente of document. Staat in `.gitignore`. |
| `.github/workflows/pages.yml` | Zet `public/` op GitHub Pages bij elke push naar `main`. |

De CSV-bestanden gebruiken een puntkomma als scheidingsteken en openen direct in Excel.

## Handmatige signalen

Tussen een raadsbesluit en de publicatie in Gemeenteblad of DSO zitten vaak weken.
Wat je eerder weet, zet je in `invoer/handmatige_signalen.csv`:

| Kolom | Inhoud |
|---|---|
| `gemeente` | Naam zoals in `gemeenten.csv`. |
| `status` | `vastgesteld`, `ontwerp` of `voorbereiding`. Leeg laten als het alleen een opmerking is. |
| `datum` | `jjjj-mm-dd`. Nodig om de status te laten meetellen. |
| `toelichting` | Wat er aan de hand is. |
| `bron` | Link naar de bron. |
| `gecontroleerd` | `ja` als je de bron zelf hebt gelezen. |

Een signaal met status en datum gaat voor als het nieuwer is dan de laatste
officiële stap. Een signaal zonder status staat alleen als opmerking bij de gemeente.
Er staan nu vier signalen in, overgenomen uit de pagina van Ruben. Hof van Twente
(vastgesteld op 24 november 2026) en Deventer zijn nagelezen; Zwolle en Ermelo niet.

Een bezoeker kan in de pagina ook zelf een statuslijst plakken. Die blijft alleen in
de eigen browser staan en komt niet in dit bestand.

## Opnieuw bouwen

Vereist Python 3.10 of hoger.

```
pip install -r requirements.txt
python scripts/build.py
```

Het script gebruikt de cache en haalt alleen op wat ontbreekt. Met `--vers` haalt het
alles opnieuw op; dat duurt voor heel Nederland ongeveer een half uur. Breekt een run
af, dan gaat de volgende verder waar de vorige stopte. De peildatum is de dag waarop
je het script draait.

Na een wijziging in `invoer/` of `scripts/instellingen.py` volstaat een run zonder
`--vers`. Die duurt een paar seconden.

### API-sleutels

Het DSO en Ruimtelijke Plannen vragen elk een API-sleutel. Het script leest die uit
twee omgevingsvariabelen en slaat ze nergens op:

| Variabele | Voor |
|---|---|
| `DSO_API_KEY` | Omgevingsdocumenten Presenteren (DSO, productie) |
| `RP_API_KEY` | Ruimtelijke Plannen Opvragen |

Instellen op Windows, eenmalig per account:

```powershell
[Environment]::SetEnvironmentVariable("DSO_API_KEY", "je-sleutel", "User")
```

Ontbreekt een sleutel, dan slaat het script die bron over en bouwt het de rest
gewoon. Zet de sleutels nooit in een bestand in deze map.

## Lokaal bekijken

De pagina laadt de kaartlagen en het detail per gemeente uit `public/data/`. Dat werkt niet
als je `index.html` als los bestand opent. Start een webserver:

```
python -m http.server 8765 --directory public
```

Open daarna `http://localhost:8765`. Een link naar één gemeente heeft de vorm
`http://localhost:8765/#GM0193`.

## Publiceren

De map `public/` is de hele site, zonder bouwstap bij de hoster. De gekozen route is
GitHub Pages: de repository staat al op GitHub en `.github/workflows/pages.yml` zet
`public/` online bij elke push naar `main`. Zet eenmalig bij Settings > Pages de bron
op GitHub Actions.

Cloudflare Pages kan ook: kies daar `public` als uitvoermap en laat het bouwcommando
leeg. Dat is pas nodig als je een eigen domein met Cloudflare-DNS wilt of de pagina
achter een toegangscontrole moet.

## Bronnen

- **Gezichten:** linked data van de RCE, class `ceo:Gezicht`, graph `instanties-rce`.
  Endpoint: `https://api.linkeddata.cultureelerfgoed.nl/datasets/rce/cho/sparql`.
  Alleen namen met formeel standpunt.
- **Gemeentegrenzen:** Bestuurlijke Gebieden van het Kadaster via de WFS van PDOK.
- **Achtergrond:** BRT Achtergrondkaart (grijs en kleur) en de landelijke luchtfoto
  (`Actueel_orthoHR`), als tegels van `service.pdok.nl`. De pagina haalt die bij het
  bekijken rechtstreeks bij PDOK op; er is geen sleutel voor nodig.
- **Bekendmakingen:** de SRU-dienst van officielebekendmakingen.nl
  (`https://repository.overheid.nl/sru`), Gemeenteblad en Staatscourant, met
  "omgevingsvisie" in de titel en de gemeente als uitgever.
- **DSO:** Omgevingsdocumenten Presenteren v8. Regelingen van het type omgevingsvisie
  en ontwerpregelingen, gezocht op de gemeente als bevoegd gezag.
- **Ruimtelijke Plannen:** Opvragen v4, plantype structuurvisie per gemeente. Hier
  staan de visies van voor de Omgevingswet.

## Hoe de status wordt bepaald

Elke bekendmaking krijgt een soort: voorbereiding, ontwerp, vastgesteld of onduidelijk.
Het script kijkt in deze volgorde:

1. Het proceduretype in de publicatie zelf (ontwerp of definitief). Dat staat in
   besluiten die via de nieuwe standaard (STOP) zijn gepubliceerd, vooral vanaf 2024.
2. De titel: reikwijdte, NRD of voornemen wijst op voorbereiding; ontwerp of ter
   inzage op een ontwerp; vastgesteld of vaststelling op een vaststelling.
3. De lopende tekst van een gewone kennisgeving.
4. De koppeling met een geconsolideerde regeling: is die er, dan is het besluit genomen.

Stap 3 en 4 staan in de data als `afgeleid = ja` en krijgen in de pagina een sterretje.

De status van de gemeente volgt uit de drie bronnen samen:

- **Datum van vaststelling:** staat de visie in het DSO, dan telt de datum waarop
  ze daar is gaan gelden. Is er een oudere vaststelling in de bekendmakingen of in
  Ruimtelijke Plannen en zit er geen ontwerp tussen die datum en de DSO-datum, dan
  is de bestaande visie alleen overgezet naar het DSO en telt de oudere datum. Zo
  houdt Apeldoorn 2022 en Arnhem 2023. Staat de visie niet in het DSO, dan telt de
  laatste vaststelling uit de bekendmakingen, en anders die uit Ruimtelijke Plannen.
- **In procedure:** er is een ontwerp (bekendmaking of DSO) of een voorbereidende
  stap van na de laatste vaststelling of wijziging.
- **Recent vastgesteld:** vaststelling minder dan twee jaar geleden.
- **Eerder vastgesteld:** oudere vaststelling.
- **Geen visie gevonden:** niets herkend in een van de bronnen.
- **Handmatig signaal:** gaat voor als het een status en datum heeft en nieuwer is
  dan de laatste stap uit de bronnen.

## Gebieden uit de visie bij een gezicht

Een omgevingsvisie in het DSO bestaat uit tekstdelen. Elk tekstdeel hangt aan een
locatie: de hele gemeente, of een eigen gebied. Zo'n gebied heeft vaak een naam en
een groep, bijvoorbeeld "Ontwikkellocatie woningen" in de groep woonlocatie.

Het script haalt per visie de gebieden op en legt ze naast de gezichten van de
gemeente. Een gebied telt mee als het een gezicht overlapt of er binnen 500 meter
van ligt (`OMGEVING` in `scripts/instellingen.py`). Per gezicht toont de pagina een
kaartje met de begrenzing van het gezicht en de gebieden eromheen.

Gebieden met een ontwikkelterm in naam of groep zijn oranje gemarkeerd. De lijst
met termen staat in `ONTWIKKELING` in `scripts/instellingen.py`: onder meer woningbouw,
transformatie, zoekgebied, ontwikkel, bedrijventerrein, hoogbouw en zonne. Dat is
een trefwoordfilter. Het markeert ook bestaande bedrijventerreinen en mist
ontwikkelingen met een andere naam.

Het script kijkt naar de geldende visies en, als dat nieuwer is, het laatste
ontwerp. Om het aantal aanroepen te beperken haalt het alleen de geometrie op van
gebieden waarvan de omhullende rechthoek bij een gezicht in de buurt komt.

## Beperkingen

- De classificatie van bekendmakingen is automatisch en niet per stuk nagelopen.
- Een ontwerp voor een wijziging of een deelvisie telt even zwaar als een ontwerp
  voor een nieuwe visie.
- De regel voor overgezette visies is een aanname. Bij een gemeente zonder oudere
  bron, zoals Dinkelland, telt de DSO-datum terwijl de visie ouder kan zijn.
- Gebieden zijn er alleen voor visies en ontwerpen in het DSO. Voor de 103
  gemeenten zonder visie in het DSO ontbreken ze, tenzij er een ontwerp is.
- De landelijke uitkomst is niet per gemeente nagelopen. Alleen Overijssel en
  Gelderland zijn vergeleken met een eerdere, handmatig gecontroleerde run.
- Twaalf gemeenten hebben geen gevonden visie. Bij de meeste is er wel een visie,
  maar zonder het woord omgevingsvisie in de titel van een bekendmaking.
- Gemeenten gebruiken de groepen bij gebieden verschillend. Arnhem zet
  bijvoorbeeld beleidsthema's in de groep bedrijventerrein. Het oranje merk is
  daardoor bij sommige gemeenten ruim.
- De 500 meter is een vaste afstand en geen schootsveld of zichtlijn.
- Een visie zonder het woord omgevingsvisie in de titel wordt gemist. Epe is om
  die reden met de hand toegevoegd (`EXTRA` in `scripts/instellingen.py`).
- Stappen zonder bekendmaking, zoals participatie of bespreking in de raad, zijn
  alleen zichtbaar als er een handmatig signaal voor is.
- De tekst van de visies is niet gelezen. De pagina toont welk gebied bij een gezicht
  ligt, niet wat de visie daar wil en of dat de kernkwaliteiten raakt.
- Een gezicht telt mee bij een gemeente als minstens 2% van het oppervlak erin ligt.
  Twee gezichten liggen daardoor in twee gemeenten.

## Uitbreiden

- **Eén regio:** zet `PROVINCIES` in `scripts/instellingen.py` op bijvoorbeeld
  `("Overijssel", "Gelderland")`. Kaart en tabel beperken zich dan tot die provincies.
- **Automatisch verversen:** een geplande GitHub Action kan het script wekelijks
  draaien. De twee API-sleutels staan dan als secrets bij de repository.
- **Tekst bij de gebieden:** per gebied bij een gezicht het bijbehorende tekstdeel
  ophalen en laten samenvatten wat de visie daar voorstelt.
- **Inhoud van de visies:** de volgende stap is de visieteksten laten lezen op
  ontwikkellocaties bij een gezicht.
