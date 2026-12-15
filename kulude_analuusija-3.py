"""
Projekt:  Tudengi kulude analüüsija (beetaversioon)
Autorid:  Uku Suursild, Henry Martti Niin

Kirjeldus:
    Programm loeb Coop Panga CSV-väljavõtte ja jagab kulud märksõnade
    järgi kategooriatesse. Kategoriseerimata kulud saab ise kategooriasse
    panna ja need salvestatakse faili kategooriad.csv. Lisaks näitab
    programm korduvaid kulusid ja seda, kas raha jätkub järgmise kuuni.

Kasutatud allikad:
    - Pythoni csv-mooduli dokumentatsioon (docs.python.org)
    - Tehisaru Claude (Anthropic): kirjutas suurema osa koodist meie
      juhiste järgi ja aitas uusi käske õppida (vt esituse kommentaari).

Sisend:
    Coop Panga väljavõte CSV-failina (Konto väljavõte → eksport CSV).
    naidis_valjavote.csv on samas vormingus väljamõeldud andmetega näidis.
"""

import csv
import os


# Märksõna -> kategooria. Esimene sobiv märksõna võidab,
# seega "apteek" on enne "konsum".
MARKSONAD = {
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
    """Lae kasutaja salvestatud märksõnad failist MARKSONAD sõnastikku."""
    if os.path.exists(KATEGOORIATE_FAIL):
        with open(KATEGOORIATE_FAIL, encoding="utf-8") as fail:
            for rida in fail:
                markson, kategooria = rida.strip().split(";")
                MARKSONAD[markson] = kategooria


def poe_nimi(selgitus):
    """Leia kaardimakse selgitusest poe nimi.

    Näide: "POS: 1111 22** **** 3333, 05.10.2026 14:01, UJULA KONSUM \\..."
    Poe nimi on kolmas komaga eraldatud osa, enne kaldkriipsu.
    """
    osad = selgitus.split(", ")
    nimi = osad[2].split("\\")[0].strip()
    if nimi.startswith("BOLT"):
        nimi = nimi[:9]  # Bolti nime lõpus on iga sõidu oma number
    return nimi


def loe_fail(failinimi):
    """Loe Coop Panga väljavõte ja tagasta kulude list.

    Iga kulu on sõnastik: saaja, selgitus, summa (positiivne arv).
    Sissetulekud jäetakse vahele.
    """
    kulud = []
    with open(failinimi, encoding="utf-8-sig") as fail:
        for rida in csv.DictReader(fail, delimiter=";"):
            summa = float(rida["Summa"].replace(",", "."))
            if summa >= 0:
                continue
            saaja = rida["Saaja/maksja nimi"]
            selgitus = rida["Selgitus"]
            if selgitus.startswith("POS:"):
                saaja = poe_nimi(selgitus)
            kulud.append({"saaja": saaja, "selgitus": selgitus,
                          "summa": -summa})
    return kulud


def leia_kategooria(kulu):
    """Tagasta kulu kategooria märksõna järgi või "Muu"."""
    tekst = (kulu["saaja"] + " " + kulu["selgitus"]).lower()
    for markson in MARKSONAD:
        if markson in tekst:
            return MARKSONAD[markson]
    return "Muu"


def prindi_kulud(kulud):
    """Prindi iga kategooria kulude summa ja kogusumma."""
    summad = {}
    for kulu in kulud:
        kategooria = leia_kategooria(kulu)
        if kategooria != "Säästmine":
            summad[kategooria] = summad.get(kategooria, 0) + kulu["summa"]
    for kategooria in summad:
        print(kategooria + ":", round(summad[kategooria], 2), "€")
    print("KOKKU:", round(sum(summad.values()), 2), "€")


def kategoriseeri(kulud):
    """Küsi "Muu" alla jäänud saajatele kategooria ja salvesta see faili."""
    kategooriad = sorted(set(MARKSONAD.values()))
    kusitud = []  # saajad, kelle kohta on juba küsitud
    for kulu in kulud:
        if leia_kategooria(kulu) != "Muu" or kulu["saaja"] in kusitud:
            continue
        kusitud.append(kulu["saaja"])
        print("\nKategoriseerimata:", kulu["saaja"])
        for i in range(len(kategooriad)):
            print(i + 1, kategooriad[i])
        valik = input("Kategooria number (Enter = jäta vahele): ")
        if valik.isdigit() and 1 <= int(valik) <= len(kategooriad):
            kategooria = kategooriad[int(valik) - 1]
            markson = kulu["saaja"].lower()
            MARKSONAD[markson] = kategooria
            with open(KATEGOORIATE_FAIL, "a", encoding="utf-8") as fail:
                fail.write(markson + ";" + kategooria + "\n")
            print("Salvestatud:", kulu["saaja"], "->", kategooria)
    print("\nKõik kulud on läbi vaadatud.")


def prindi_korduvad(kulud):
    """Prindi saajad, kellele on makstud vähemalt 3 korda."""
    korrad = {}
    for kulu in kulud:
        if leia_kategooria(kulu) != "Säästmine":
            korrad[kulu["saaja"]] = korrad.get(kulu["saaja"], 0) + 1
    for saaja in korrad:
        if korrad[saaja] >= 3:
            print(saaja + ":", korrad[saaja], "korda")


def kas_raha_jatkub(kulud):
    """Arvuta päevakulu ja ütle, kas kontol olev raha jätkub 30 päevaks.

    Üüri (kategooria Elamine) ja säästmist ei arvestata.
    """
    kokku = 0
    for kulu in kulud:
        if leia_kategooria(kulu) not in ("Elamine", "Säästmine"):
            kokku += kulu["summa"]
    paevakulu = kokku / 30
    jaak = float(input("Kui palju raha on kontol (€)? "))
    print("Keskmine päevakulu:", round(paevakulu, 2), "€")
    if jaak >= paevakulu * 30:
        print("Raha jätkub järgmise toetuseni.")
    else:
        print("Raha saab otsa umbes", int(jaak / paevakulu), "päeva pärast.")


def main():
    """Loe väljavõte ja näita menüüd, kuni kasutaja väljub."""
    print("=== Tudengi kulude analüüsija ===")
    failinimi = input("Coop Panga väljavõtte failinimi: ")
    lae_marksonad()
    kulud = loe_fail(failinimi)
    print("Laetud", len(kulud), "kulu.")

    while True:
        print("\n1 – Kulud kategooriate kaupa")
        print("2 – Kategoriseeri kulud")
        print("3 – Korduvad kulud")
        print("4 – Kas raha jätkub?")
        print("0 – Välju")
        valik = input("Vali: ")
        if valik == "1":
            prindi_kulud(kulud)
        elif valik == "2":
            kategoriseeri(kulud)
        elif valik == "3":
            prindi_korduvad(kulud)
        elif valik == "4":
            kas_raha_jatkub(kulud)
        elif valik == "0":
            break


main()
