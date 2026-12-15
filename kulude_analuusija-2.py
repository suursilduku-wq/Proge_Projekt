"""
Projekt:  Tudengi kulude analüüsija (beetaversioon)
Autorid:  Uku Suursild, Henry Martti Niin

Kirjeldus:
    Programm loeb Coop Panga CSV-väljavõtte ja jagab kulud märksõnade
    järgi kategooriatesse. Kategoriseerimata kulud saab ise kategooriasse
    panna (valikud salvestatakse faili kategooriad.csv). Lisaks leiab
    programm korduvad kulud ja ennustab, kas raha jätkub järgmise
    õppetoetuseni.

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
from datetime import date, datetime


# Märksõna (väikeste tähtedega) -> kategooria. Esimene sobiv märksõna
# võidab, seega "apteek" on enne "konsum".
VAIKIMISI_MARKSONAD = {
    "apteek": "Tervis",
    "konsum": "Toit", "maksimark": "Toit", "rimi": "Toit",
    "selver": "Toit", "lidl": "Toit", "maxima": "Toit",
    "wolt": "Toidukuller", "bolt.eu/d": "Toidukuller",
    "bolt": "Transport", "elron": "Transport",
    "spotify": "Meelelahutus", "kino": "Meelelahutus",
    "moku": "Väljas käimine", "kohvik": "Väljas käimine",
    "cafe": "Väljas käimine",
    "uhiselamu": "Elamine",
    "rahasahtlisse": "Säästmine",
}

KATEGOORIATE_FAIL = "kategooriad.csv"


def lae_marksonad():
    """Tagasta märksõnad: kõigepealt kasutaja omad failist, siis vaikimisi.

    Kasutaja märksõnad on eespool, et need võidaksid vaikimisi omasid.
    """
    marksonad = {}
    if os.path.exists(KATEGOORIATE_FAIL):
        with open(KATEGOORIATE_FAIL, encoding="utf-8") as fail:
            for rida in csv.reader(fail, delimiter=";"):
                marksonad[rida[0]] = rida[1]
    for markson in VAIKIMISI_MARKSONAD:
        if markson not in marksonad:
            marksonad[markson] = VAIKIMISI_MARKSONAD[markson]
    return marksonad


def salvesta_markson(markson, kategooria):
    """Lisa märksõna ja kategooria faili kategooriad.csv lõppu."""
    with open(KATEGOORIATE_FAIL, "a", encoding="utf-8", newline="") as fail:
        csv.writer(fail, delimiter=";").writerow([markson, kategooria])


def leia_kaupmees(selgitus):
    """Leia kaardimakse selgitusest poe nimi.

    Näide: "POS: 1111 22** **** 3333, 05.10.2026 14:01, UJULA KONSUM \\..."
    -> "UJULA KONSUM" (kolmas komaga osa, enne kaldkriipsu).
    """
    osad = selgitus.split(", ", 2)
    if len(osad) < 3:
        return selgitus
    nimi = osad[2].split("\\")[0].strip()
    # Bolti nime lõpus on iga sõidu oma number: "BOLT.EU/R/2610040120".
    if nimi.startswith("BOLT"):
        nimi = nimi[:9]
    return nimi


def loe_fail(failinimi):
    """Loe Coop Panga väljavõte ja tagasta tehingute list sõnastikena.

    Tõstatab ValueError'i, kui fail pole Coop Panga vormingus.
    """
    tehingud = []
    with open(failinimi, encoding="utf-8-sig") as fail:
        lugeja = csv.DictReader(fail, delimiter=";")
        if "Saaja/maksja nimi" not in lugeja.fieldnames:
            raise ValueError("See ei ole Coop Panga väljavõte.")
        for rida in lugeja:
            saaja = rida["Saaja/maksja nimi"]
            # Kaardimaksel on saaja asemel kaardi number.
            if saaja.startswith("Kaart") or saaja == "":
                saaja = leia_kaupmees(rida["Selgitus"])
            tehingud.append({
                "kuupaev": datetime.strptime(rida["Kuupäev"], "%d.%m.%Y"),
                "saaja": saaja,
                "selgitus": rida["Selgitus"],
                "summa": float(rida["Summa"].replace(",", ".")),
            })
    return tehingud


def lisa_kategooriad(tehingud, marksonad):
    """Lisa igale tehingule kategooria esimese sobiva märksõna järgi."""
    for tehing in tehingud:
        tekst = (tehing["saaja"] + " " + tehing["selgitus"]).lower()
        tehing["kategooria"] = "Muu"
        for markson in marksonad:
            if markson in tekst:
                tehing["kategooria"] = marksonad[markson]
                break


def kulud(tehingud):
    """Tagasta ainult kulutused (summa < 0, mitte säästmine)."""
    tulemus = []
    for tehing in tehingud:
        if tehing["summa"] < 0 and tehing["kategooria"] != "Säästmine":
            tulemus.append(tehing)
    return tulemus


def euro(summa):
    """Vorminda summa eesti moodi, nt 23.4 -> '23,40 €'."""
    return f"{summa:.2f} €".replace(".", ",")


def prindi_kulud(tehingud):
    """Prindi kulud kategooriate kaupa: summa ja protsent kogukulust."""
    summad = {}
    for tehing in kulud(tehingud):
        kategooria = tehing["kategooria"]
        summad[kategooria] = summad.get(kategooria, 0) - tehing["summa"]
    kokku = sum(summad.values())
    if kokku == 0:
        print("Kulusid ei leitud.")
        return
    for kategooria in sorted(summad, key=summad.get, reverse=True):
        summa = summad[kategooria]
        print(f"{kategooria:<16}{euro(summa):>12}{summa / kokku:>6.0%}")
    print("-" * 34)
    print(f"{'KOKKU':<16}{euro(kokku):>12}")


def margenda_kulud(tehingud, marksonad):
    """Lase kasutajal "Muu" alla jäänud saajatele kategooria valida.

    Valik tehakse numbriga ja salvestatakse faili kategooriad.csv.
    """
    saajad = []
    for tehing in kulud(tehingud):
        if tehing["kategooria"] == "Muu" and tehing["saaja"] not in saajad:
            saajad.append(tehing["saaja"])
    if not saajad:
        print("Kõik kulud on juba kategoriseeritud.")
        return

    for saaja in saajad:
        kategooriad = sorted(set(marksonad.values()) - {"Säästmine"})
        print(f"\nKategoriseerimata: {saaja}")
        for nr in range(len(kategooriad)):
            print(f"  {nr + 1} {kategooriad[nr]}")
        print("  0 Uus kategooria   Enter = jäta vahele   q = lõpeta")
        valik = input("Vali: ").strip()

        if valik == "q":
            break
        elif valik == "0":
            kategooria = input("Uue kategooria nimi: ").strip().capitalize()
        elif valik.isdigit() and 1 <= int(valik) <= len(kategooriad):
            kategooria = kategooriad[int(valik) - 1]
        else:
            continue
        if kategooria != "":
            salvesta_markson(saaja.lower(), kategooria)
            marksonad[saaja.lower()] = kategooria
            print(f"Salvestatud: {saaja} → {kategooria}")
    lisa_kategooriad(tehingud, marksonad)


def prindi_korduvad(tehingud):
    """Prindi saajad, kellele on makstud vähemalt 3 korda.

    Aastane summa on hinnang: kuu kulu * 12.
    """
    korrad = {}
    summad = {}
    for tehing in kulud(tehingud):
        saaja = tehing["saaja"]
        korrad[saaja] = korrad.get(saaja, 0) + 1
        summad[saaja] = summad.get(saaja, 0) - tehing["summa"]
    leitud = False
    for saaja in sorted(summad, key=summad.get, reverse=True):
        if korrad[saaja] >= 3:
            leitud = True
            print(f"{saaja[:22]:<22}{korrad[saaja]:>3} korda"
                  f"{euro(summad[saaja]):>11}"
                  f"   aastas ~{summad[saaja] * 12:.0f} €")
    if not leitud:
        print("Korduvaid kulusid ei leitud.")


def ennusta(tehingud):
    """Ennusta, kas raha jätkub järgmise kuu 1. kuupäevani (toetuseni)."""
    while True:
        try:
            jaak = float(input("Kui palju raha on kontol (€)? ")
                         .replace(",", "."))
            break
        except ValueError:
            print("Palun sisesta arv, nt 112,40")

    # Keskmine päevakulu ilma üürita (üür on kord kuus).
    kokku = 0
    for tehing in kulud(tehingud):
        if tehing["kategooria"] != "Elamine":
            kokku -= tehing["summa"]
    paevi_valjavottes = (tehingud[-1]["kuupaev"]
                         - tehingud[0]["kuupaev"]).days + 1
    paevakulu = kokku / paevi_valjavottes

    tana = date.today()
    if tana.month == 12:
        toetus = date(tana.year + 1, 1, 1)
    else:
        toetus = date(tana.year, tana.month + 1, 1)
    paevi = (toetus - tana).days
    alles = jaak - paevakulu * paevi

    print(f"\nKeskmine päevakulu: {euro(paevakulu)}")
    print(f"Toetuseni ({toetus:%d.%m.%Y}) on {paevi} päeva.")
    if alles >= 0:
        print(f"Raha jätkub. Toetuse päevaks jääb alles {euro(alles)}.")
    else:
        print(f"Raha jääb puudu {euro(-alles)}. Et raha jätkuks, "
              f"kuluta päevas kuni {euro(jaak / paevi)}.")


def main():
    """Loe väljavõte ja näita menüüd, kuni kasutaja väljub."""
    print("=== Tudengi kulude analüüsija ===")
    print("Programm loeb Coop Panga CSV-väljavõtet.")
    while True:
        failinimi = input("Faili nimi (nt naidis_valjavote.csv): ")
        try:
            tehingud = loe_fail(failinimi)
            break
        except FileNotFoundError:
            print("Faili ei leitud. Kas fail on programmiga samas kaustas?")
        except ValueError as viga:
            print(viga, "Laadi väljavõte alla Coop Panga internetipangast.")

    marksonad = lae_marksonad()
    lisa_kategooriad(tehingud, marksonad)
    print(f"Laetud {len(tehingud)} tehingut.")

    while True:
        print("\n1 – Kulud kategooriate kaupa")
        print("2 – Kategoriseeri kulud")
        print("3 – Korduvad kulud")
        print("4 – Kas raha jätkub toetuseni?")
        print("0 – Välju")
        valik = input("Vali: ")
        print()
        if valik == "1":
            prindi_kulud(tehingud)
        elif valik == "2":
            margenda_kulud(tehingud, marksonad)
        elif valik == "3":
            prindi_korduvad(tehingud)
        elif valik == "4":
            ennusta(tehingud)
        elif valik == "0":
            print("Head aega!")
            break
        else:
            print("Tundmatu valik, proovi uuesti.")


if __name__ == "__main__":
    main()
