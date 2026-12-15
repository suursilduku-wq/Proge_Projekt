"""
Projekt:  Tudengi kulude analüüsija (beetaversioon)
Autorid:  Uku Suursild, Henry Martti Niin

Kirjeldus:
    Programm loeb Coop Panga CSV-väljavõtte ja jagab kulud märksõnade
    järgi kategooriatesse. Menüüst saab:
      1) vaadata kulusid kategooriate kaupa tabelina,
      2) näha kulusid tulp- ja sektordiagrammil,
      3) panna kategoriseerimata kulud ise õigesse kategooriasse
         (valikud salvestatakse faili kategooriad.csv),
      4) leida korduvad kulud koos aastase summaga,
      5) ennustada, millal raha enne järgmist õppetoetust otsa saab.

Kasutatud allikad:
    - Pythoni csv-moodul: https://docs.python.org/3/library/csv.html
    - Pythoni datetime-moodul:
      https://docs.python.org/3/library/datetime.html
    - matplotlib: https://matplotlib.org/stable/
    - Tehisaru Claude (Anthropic): kirjutas suurema osa koodist meie
      juhiste järgi ja aitas uusi käske õppida (vt esituse kommentaari).

Sisend:
    Coop Panga väljavõte CSV-failina (Konto väljavõte → eksport CSV).
    naidis_valjavote.csv on samas vormingus väljamõeldud andmetega näidis.

Käivitamine:
    python kulude_analuusija.py   (vajab teeki matplotlib)
"""

import csv
import os
from datetime import date, datetime, timedelta

import matplotlib.pyplot as plt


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

# Kategooriad, mida keskmise päevakulu arvutamisel ei arvestata:
# üür on kord kuus ja säästmine ei ole kulutus.
MITTE_PAEVAKULU = {"Elamine", "Säästmine"}

KUUPAEVA_VORMING = "%d.%m.%Y"

# Märksõnad, mida programm kasutab. Täidetakse funktsioonis lae_marksonad().
marksonad = {}


# ---------- Märksõnad ja kategooriad ----------

def lae_marksonad():
    """Lae märksõnad: kõigepealt kasutaja omad failist, siis vaikimisi.

    Kasutaja märksõnad on eespool, et need võidaksid vaikimisi omasid.
    """
    marksonad.clear()
    if os.path.exists(KATEGOORIATE_FAIL):
        with open(KATEGOORIATE_FAIL, encoding="utf-8") as fail:
            for rida in csv.reader(fail, delimiter=";"):
                if len(rida) == 2:
                    marksonad[rida[0]] = rida[1]
    for markson, kategooria in VAIKIMISI_MARKSONAD.items():
        marksonad.setdefault(markson, kategooria)


def salvesta_markson(markson, kategooria):
    """Lisa märksõna faili kategooriad.csv ja programmi mällu."""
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


# ---------- Faili lugemine ----------

def leia_kaupmees(selgitus):
    """Leia kaardimakse selgitusest poe nimi.

    Näide: "POS: 1111 22** **** 3333, 05.10.2026 14:01, UJULA KONSUM \\..."
    -> "UJULA KONSUM" (kolmas komaga osa, enne kaldkriipsu).
    Lõpus olev tellimuse number eemaldatakse, et sama poe maksed
    oleksid sama nimega: "BOLT.EU/R/2610040120" -> "BOLT.EU/R".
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


# ---------- 1. ja 2. Kulud kategooriate kaupa ----------

def kulud_kategooriate_kaupa(tehingud):
    """Tagasta sõnastik kategooria -> kulude summa, suurimast väiksemani."""
    summad = {}
    for tehing in kulud(tehingud):
        kategooria = leia_kategooria(tehing)
        summad[kategooria] = summad.get(kategooria, 0) - tehing["summa"]
    return dict(sorted(summad.items(), key=lambda x: x[1], reverse=True))


def prindi_kulud(summad):
    """Prindi kulud tabelina: kategooria, summa ja protsent kogukulust."""
    kokku = sum(summad.values())
    if kokku == 0:
        print("Kulusid ei leitud.")
        return
    for kategooria, summa in summad.items():
        print(f"{kategooria:<16}{euro(summa):>12}{summa / kokku:>6.0%}")
    print("-" * 34)
    print(f"{'KOKKU':<16}{euro(kokku):>12}")


def joonista_graafik(summad):
    """Joonista kulude tulp- ja sektordiagramm kõrvuti ühte aknasse."""
    if not summad:
        print("Kulusid ei leitud.")
        return
    nimed = list(summad.keys())
    vaartused = list(summad.values())
    joonis, (tulbad, sektor) = plt.subplots(1, 2, figsize=(12, 5))

    tulbad.bar(nimed, vaartused, color="#4C72B0")
    tulbad.set_title("Kulud kategooriate kaupa")
    tulbad.set_ylabel("Eurot")
    tulbad.tick_params(axis="x", rotation=30)
    for i, summa in enumerate(vaartused):
        tulbad.text(i, summa, euro(summa), ha="center", va="bottom")

    # Protsent ainult vähemalt 5% sektoritel, nimed legendis.
    sektor.pie(vaartused, startangle=90, counterclock=False,
               autopct=lambda p: f"{p:.0f}%" if p >= 5 else "")
    sektor.legend(nimed, loc="center left", bbox_to_anchor=(1, 0.5))
    sektor.set_title("Kulude osakaal")

    joonis.tight_layout()
    plt.show()


# ---------- 3. Kategoriseerimata kulude märgendamine ----------

def kategoriseerimata(tehingud):
    """Tagasta "Muu" alla jäänud kulud saaja kaupa: saaja -> [arv, summa]."""
    saajad = {}
    for tehing in kulud(tehingud):
        if leia_kategooria(tehing) == "Muu":
            arv, summa = saajad.get(tehing["saaja"], [0, 0])
            saajad[tehing["saaja"]] = [arv + 1, summa - tehing["summa"]]
    return saajad


def margenda_kulud(tehingud):
    """Lase kasutajal kategoriseerimata kuludele numbriga kategooria valida.

    Enter jätab saaja vahele, "q" lõpetab. Valik salvestatakse faili.
    """
    saajad = kategoriseerimata(tehingud)
    if not saajad:
        print("Kõik kulud on juba kategoriseeritud.")
        return
    for saaja, (arv, summa) in saajad.items():
        kategooriad = sorted(set(marksonad.values()) - {"Säästmine"})
        print(f"\nKategoriseerimata: {saaja} "
              f"({arv} tehing(ut), kokku {euro(summa)})")
        for nr, kategooria in enumerate(kategooriad, start=1):
            print(f"  {nr} {kategooria}")
        print("  0 Uus kategooria   Enter = jäta vahele   q = lõpeta")
        valik = input("Vali: ").strip().lower()

        if valik == "q":
            break
        if valik == "":
            continue
        if valik == "0":
            uus = input("Uue kategooria nimi: ").strip()
            if uus == "":
                continue
            kategooria = uus.capitalize()
        elif valik.isdigit() and 1 <= int(valik) <= len(kategooriad):
            kategooria = kategooriad[int(valik) - 1]
        else:
            print("Tundmatu valik, jätan vahele.")
            continue
        salvesta_markson(saaja.lower(), kategooria)
        print(f"Salvestatud: {saaja} → {kategooria}")


# ---------- 4. Korduvad kulud ----------

def korduvad_kulud(tehingud, piir=3):
    """Leia saajad, kellele on makstud vähemalt `piir` korda.

    Tagastab listi (saaja, arv, summa, aastas), aastase summa järgi
    suurimast väiksemani. Aastane summa on hinnang perioodi põhjal.
    """
    saajad = {}
    for tehing in kulud(tehingud):
        arv, summa = saajad.get(tehing["saaja"], (0, 0))
        saajad[tehing["saaja"]] = (arv + 1, summa - tehing["summa"])
    paevad = perioodi_paevad(tehingud)
    tulemus = [(saaja, arv, summa, summa / paevad * 365)
               for saaja, (arv, summa) in saajad.items() if arv >= piir]
    return sorted(tulemus, key=lambda x: x[3], reverse=True)


def prindi_korduvad(korduvad):
    """Prindi korduvad kulud tabelina."""
    if not korduvad:
        print("Korduvaid kulusid ei leitud.")
        return
    for saaja, arv, summa, aastas in korduvad:
        print(f"{saaja[:22]:<22}{arv:>3} korda{euro(summa):>11}"
              f"   aastas ~{aastas:.0f} €")


# ---------- 5. Raha lõppemise ennustus ----------

def leia_toetuse_kuupaev(tehingud):
    """Leia viimase õppetoetuse kuupäev ja paku järgmine (kuu hiljem)."""
    toetused = [t["kuupaev"] for t in tehingud
                if t["summa"] > 0 and "toetus" in t["selgitus"].lower()]
    if not toetused:
        return None
    viimane = toetused[-1]
    aasta = viimane.year + viimane.month // 12
    kuu = viimane.month % 12 + 1
    paev = min(viimane.day, 28)  # 28 sobib iga kuu puhul
    return date(aasta, kuu, paev)


def keskmine_paevakulu(tehingud):
    """Keskmine kulu päevas ilma üüri ja säästmiseta."""
    kokku = sum(-t["summa"] for t in kulud(tehingud)
                if leia_kategooria(t) not in MITTE_PAEVAKULU)
    return kokku / perioodi_paevad(tehingud)


def kusi_arv(kusimus):
    """Küsi kasutajalt arvu, kuni sisestatakse korrektne väärtus."""
    while True:
        try:
            return float(input(kusimus).replace(",", ".").strip())
        except ValueError:
            print("Palun sisesta arv, nt 112,40")


def kusi_kuupaev(kusimus, vaikimisi):
    """Küsi kuupäeva (pp.kk.aaaa); tühi vastus annab vaikimisi."""
    while True:
        vastus = input(f"{kusimus} [{vaikimisi:%d.%m.%Y}]: ").strip()
        if vastus == "":
            return vaikimisi
        try:
            return datetime.strptime(vastus, KUUPAEVA_VORMING).date()
        except ValueError:
            print("Palun sisesta kuupäev kujul pp.kk.aaaa")


def ennusta(tehingud):
    """Küsi kontojääk ja ennusta, kas raha jätkub järgmise toetuseni."""
    tana = date.today()
    toetus = leia_toetuse_kuupaev(tehingud)
    if toetus is None or toetus <= tana:
        toetus = date(tana.year + tana.month // 12, tana.month % 12 + 1, 1)
    kontojaak = kusi_arv("Kui palju raha on praegu kontol (€)? ")
    toetus = kusi_kuupaev("Järgmise õppetoetuse kuupäev", toetus)

    paevakulu = keskmine_paevakulu(tehingud)
    paevi = max((toetus - tana).days, 1)
    jaak = kontojaak - paevakulu * paevi
    print(f"\nKeskmine päevakulu (ilma üüri ja säästmiseta): "
          f"{euro(paevakulu)}")
    if paevakulu == 0 or jaak >= 0:
        print(f"Raha jätkub toetuseni. Alles jääb umbes {euro(jaak)}.")
    else:
        otsas = tana + timedelta(days=int(kontojaak / paevakulu))
        print(f"Raha saab otsa umbes {otsas:%d.%m.%Y}, "
              f"{(toetus - otsas).days} päeva enne toetust.")
        print(f"Et raha jätkuks, võiksid kulutada päevas kuni "
              f"{euro(kontojaak / paevi)}.")


# ---------- Põhiprogramm ----------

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

    while True:
        print("\n1 – Kulud kategooriate kaupa")
        print("2 – Graafik")
        print("3 – Kategoriseeri kulud")
        print("4 – Korduvad kulud")
        print("5 – Millal raha otsa saab?")
        print("0 – Välju")
        valik = input("Vali: ").strip()
        print()
        if valik == "1":
            prindi_kulud(kulud_kategooriate_kaupa(tehingud))
        elif valik == "2":
            joonista_graafik(kulud_kategooriate_kaupa(tehingud))
        elif valik == "3":
            margenda_kulud(tehingud)
        elif valik == "4":
            prindi_korduvad(korduvad_kulud(tehingud))
        elif valik == "5":
            ennusta(tehingud)
        elif valik == "0":
            print("Head aega!")
            break
        else:
            print("Tundmatu valik, proovi uuesti.")


if __name__ == "__main__":
    main()
