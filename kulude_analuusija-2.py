"""
Projekt:  Tudengi kulude analüüsija (beetaversioon)
Autorid:  Uku Suursild, Henry Martti Niin

Kirjeldus:
    Programm loeb Coop Panga CSV-väljavõtte ja jagab kulud märksõnade
    järgi kategooriatesse. Menüüst saab vaadata kulusid kategooriate
    kaupa, panna kategoriseerimata kulud ise õigesse kategooriasse
    (valikud salvestatakse faili kategooriad.csv), leida korduvad kulud
    ja ennustada, millal raha enne järgmist õppetoetust otsa saab.

Kasutatud allikad:
    - Pythoni csv- ja datetime-mooduli dokumentatsioon (docs.python.org)
    - Tehisaru Claude (Anthropic): kirjutas suurema osa koodist meie
      juhiste järgi ja aitas uusi käske õppida (vt esituse kommentaari).

Sisend:
    Coop Panga väljavõte CSV-failina (Konto väljavõte → eksport CSV).
    naidis_valjavote.csv on samas vormingus väljamõeldud andmetega näidis.
"""

import csv
import os
from datetime import date, datetime, timedelta


# Vaikimisi märksõnad (väikeste tähtedega) -> kategooria. Järjekord on
# oluline: esimene sobiv märksõna võidab, seega "apteek" on enne "konsum".
VAIKIMISI_MARKSONAD = {
    "apteek": "Tervis", "apte": "Tervis",
    "konsum": "Toit", "maksimark": "Toit", "rimi": "Toit",
    "selver": "Toit", "lidl": "Toit", "maxima": "Toit", "prisma": "Toit",
    "wolt": "Toidukuller", "bolt.eu/d": "Toidukuller",
    "bolt": "Transport", "elron": "Transport",
    "spotify": "Meelelahutus", "kino": "Meelelahutus",
    "moku": "Väljas käimine", "pahad poisid": "Väljas käimine",
    "kohvik": "Väljas käimine", "cafe": "Väljas käimine",
    "uhiselamu": "Elamine",
    "rahasahtlisse": "Säästmine",
}

# Fail, kuhu salvestatakse kasutaja enda määratud kategooriad.
KATEGOORIATE_FAIL = "kategooriad.csv"

# Neid ei arvestata päevakulus: üür on kord kuus, säästmine pole kulu.
MITTE_PAEVAKULU = {"Elamine", "Säästmine"}

KUUPAEVA_VORMING = "%d.%m.%Y"

# Kasutatavad märksõnad, täidetakse funktsioonis lae_marksonad().
marksonad = {}


def lae_marksonad():
    """Lae kasutaja märksõnad failist, nende järele vaikimisi omad."""
    marksonad.clear()
    if os.path.exists(KATEGOORIATE_FAIL):
        with open(KATEGOORIATE_FAIL, encoding="utf-8") as fail:
            for rida in csv.reader(fail, delimiter=";"):
                if len(rida) == 2:
                    marksonad[rida[0]] = rida[1]
    for markson, kategooria in VAIKIMISI_MARKSONAD.items():
        marksonad.setdefault(markson, kategooria)


def salvesta_markson(markson, kategooria):
    """Lisa märksõna faili kategooriad.csv ja lae märksõnad uuesti."""
    with open(KATEGOORIATE_FAIL, "a", encoding="utf-8", newline="") as fail:
        csv.writer(fail, delimiter=";").writerow([markson, kategooria])
    lae_marksonad()


def leia_kategooria(tehing):
    """Tagasta tehingu kategooria esimese sobiva märksõna järgi."""
    tekst = (tehing["saaja"] + " " + tehing["selgitus"]).lower()
    for markson, kategooria in marksonad.items():
        if markson in tekst:
            return kategooria
    return "Muu"


def leia_kaupmees(selgitus):
    """Leia kaardimakse selgitusest poe nimi.

    Näide: "POS: 1111 22** **** 3333, 05.10.2026 14:01, UJULA KONSUM \\..."
    -> "UJULA KONSUM". Tellimuse number lõpust eemaldatakse:
    "BOLT.EU/R/2610040120" -> "BOLT.EU/R".
    """
    osad = selgitus.split(", ", 2)
    if len(osad) < 3:
        return selgitus.strip()
    nimi = osad[2].split("\\")[0].strip()
    algus, _, lopp = nimi.rpartition("/")
    if algus and lopp.isdigit():
        nimi = algus
    return nimi


def loe_fail(failinimi):
    """Loe Coop Panga väljavõte ja tagasta tehingute list sõnastikena.

    Tõstatab ValueError'i, kui fail pole Coop Panga vormingus.
    """
    tehingud = []
    with open(failinimi, encoding="utf-8-sig") as fail:
        lugeja = csv.DictReader(fail, delimiter=";")
        if "Saaja/maksja nimi" not in (lugeja.fieldnames or []):
            raise ValueError("See ei ole Coop Panga väljavõte.")
        for rida in lugeja:
            try:
                selgitus = rida["Selgitus"].strip()
                saaja = rida["Saaja/maksja nimi"].strip()
                # Kaardimaksel on saaja asemel kaardi number.
                if saaja.startswith("Kaart") or saaja == "":
                    saaja = leia_kaupmees(selgitus)
                tehingud.append({
                    "kuupaev": datetime.strptime(
                        rida["Kuupäev"], KUUPAEVA_VORMING).date(),
                    "saaja": saaja,
                    "selgitus": selgitus,
                    "summa": float(rida["Summa"].replace(",", ".")),
                })
            except (ValueError, KeyError):
                continue  # vigane rida, jätame vahele
    tehingud.sort(key=lambda t: t["kuupaev"])
    return tehingud


def kulud(tehingud):
    """Tagasta ainult kulutused (summa < 0, mitte säästmine)."""
    return [t for t in tehingud
            if t["summa"] < 0 and leia_kategooria(t) != "Säästmine"]


def perioodi_paevad(tehingud):
    """Tagasta, mitu päeva väljavõte hõlmab (vähemalt 1)."""
    if not tehingud:
        return 1
    return (tehingud[-1]["kuupaev"] - tehingud[0]["kuupaev"]).days + 1


def euro(summa):
    """Vorminda summa eesti moodi, nt 23.4 -> '23,40 €'."""
    return f"{summa:.2f} €".replace(".", ",")


def prindi_kulud(tehingud):
    """Prindi kulud kategooriate kaupa: summa ja protsent kogukulust."""
    summad = {}
    for tehing in kulud(tehingud):
        kategooria = leia_kategooria(tehing)
        summad[kategooria] = summad.get(kategooria, 0) - tehing["summa"]
    kokku = sum(summad.values())
    if kokku == 0:
        print("Kulusid ei leitud.")
        return
    for kategooria, summa in sorted(summad.items(), key=lambda x: x[1],
                                    reverse=True):
        print(f"{kategooria:<16}{euro(summa):>12}{summa / kokku:>6.0%}")
    print("-" * 34)
    print(f"{'KOKKU':<16}{euro(kokku):>12}")


def margenda_kulud(tehingud):
    """Lase kasutajal "Muu" alla jäänud kuludele numbriga kategooria valida.

    Kulud on saaja kaupa; iga valik salvestatakse faili kategooriad.csv.
    """
    saajad = {}  # saaja -> [tehingute arv, summa]
    for tehing in kulud(tehingud):
        if leia_kategooria(tehing) == "Muu":
            arv, summa = saajad.get(tehing["saaja"], [0, 0])
            saajad[tehing["saaja"]] = [arv + 1, summa - tehing["summa"]]
    if not saajad:
        print("Kõik kulud on juba kategoriseeritud.")
        return

    for saaja, (arv, summa) in saajad.items():
        kategooriad = sorted(set(marksonad.values()) - {"Säästmine"})
        print(f"\n{saaja}: {arv} tehing(ut), kokku {euro(summa)}")
        for nr, kategooria in enumerate(kategooriad, start=1):
            print(f"  {nr} {kategooria}")
        print("  0 Uus kategooria   Enter = jäta vahele   q = lõpeta")
        valik = input("Vali: ").strip().lower()

        if valik == "q":
            break
        if valik == "0":
            kategooria = input("Uue kategooria nimi: ").strip().capitalize()
        elif valik.isdigit() and 1 <= int(valik) <= len(kategooriad):
            kategooria = kategooriad[int(valik) - 1]
        else:
            kategooria = ""
        if kategooria:
            salvesta_markson(saaja.lower(), kategooria)
            print(f"Salvestatud: {saaja} → {kategooria}")


def prindi_korduvad(tehingud, piir=3):
    """Prindi saajad, kellele on makstud vähemalt `piir` korda.

    Aastane summa on hinnang perioodi kulude põhjal.
    """
    saajad = {}
    for tehing in kulud(tehingud):
        arv, summa = saajad.get(tehing["saaja"], (0, 0))
        saajad[tehing["saaja"]] = (arv + 1, summa - tehing["summa"])
    paevad = perioodi_paevad(tehingud)
    korduvad = [(s, arv, summa) for s, (arv, summa) in saajad.items()
                if arv >= piir]
    if not korduvad:
        print("Korduvaid kulusid ei leitud.")
    for saaja, arv, summa in sorted(korduvad, key=lambda x: x[2],
                                    reverse=True):
        print(f"{saaja[:22]:<22}{arv:>3} korda{euro(summa):>11}"
              f"   aastas ~{summa / paevad * 365:.0f} €")


def jargmine_toetus(tehingud):
    """Paku järgmise õppetoetuse kuupäev (vaikimisi järgmise kuu 1.)."""
    tana = date.today()
    toetused = [t["kuupaev"] for t in tehingud
                if t["summa"] > 0 and "toetus" in t["selgitus"].lower()]
    paev = min(toetused[-1].day, 28) if toetused else 1
    kuup = date(tana.year, tana.month, 1) + timedelta(days=32)
    kuup = kuup.replace(day=paev)
    if toetused and date(tana.year, tana.month, paev) > tana:
        kuup = date(tana.year, tana.month, paev)
    return kuup


def ennusta(tehingud):
    """Küsi kontojääk ja ennusta, kas raha jätkub järgmise toetuseni."""
    while True:
        try:
            jaak = float(input("Kui palju raha on praegu kontol (€)? ")
                         .replace(",", "."))
            break
        except ValueError:
            print("Palun sisesta arv, nt 112,40")

    tana = date.today()
    toetus = jargmine_toetus(tehingud)
    paevakulu = sum(-t["summa"] for t in kulud(tehingud)
                    if leia_kategooria(t) not in MITTE_PAEVAKULU
                    ) / perioodi_paevad(tehingud)
    paevi = max((toetus - tana).days, 1)
    jaak_toetusel = jaak - paevakulu * paevi

    print(f"\nJärgmine õppetoetus: {toetus:%d.%m.%Y} ({paevi} päeva)")
    print(f"Keskmine päevakulu (ilma üüri ja säästmiseta): "
          f"{euro(paevakulu)}")
    if paevakulu == 0 or jaak_toetusel >= 0:
        print(f"Raha jätkub. Toetuse päevaks jääb umbes "
              f"{euro(jaak_toetusel)}.")
    else:
        otsas = tana + timedelta(days=int(jaak / paevakulu))
        print(f"Raha saab otsa umbes {otsas:%d.%m.%Y}, "
              f"{(toetus - otsas).days} päeva enne toetust.")
        print(f"Et raha jätkuks, kuluta päevas kuni {euro(jaak / paevi)}.")


def main():
    """Loe väljavõte ja näita menüüd, kuni kasutaja väljub."""
    print("=== Tudengi kulude analüüsija ===")
    print("Programm loeb Coop Panga CSV-väljavõtet.")
    lae_marksonad()
    while True:
        failinimi = input("Faili nimi (nt naidis_valjavote.csv): ").strip()
        try:
            tehingud = loe_fail(failinimi)
            break
        except FileNotFoundError:
            print("Faili ei leitud. Kas fail on programmiga samas kaustas?")
        except ValueError as viga:
            print(viga, "Laadi väljavõte alla Coop Panga internetipangast.")
    print(f"Laetud {len(tehingud)} tehingut.")

    menuu = {"1": ("Kulud kategooriate kaupa", prindi_kulud),
             "2": ("Kategoriseeri kulud", margenda_kulud),
             "3": ("Korduvad kulud", prindi_korduvad),
             "4": ("Millal raha otsa saab?", ennusta)}
    while True:
        print()
        for nr, (nimi, _) in menuu.items():
            print(f"{nr} – {nimi}")
        print("0 – Välju")
        valik = input("Vali: ").strip()
        print()
        if valik == "0":
            print("Head aega!")
            break
        if valik in menuu:
            menuu[valik][1](tehingud)
        else:
            print("Tundmatu valik, proovi uuesti.")


if __name__ == "__main__":
    main()
