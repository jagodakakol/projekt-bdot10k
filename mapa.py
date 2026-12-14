# mapa.py – przeglądarka danych BDOT10k całego powiatu
# Projekt z Geometrii obliczeniowej, dr hab. inż. Waldemar Izdebski
#
# Historia kroków:
# Kroki 1–3: odczyt GML, okienko z mapą (przeliczanie współrzędnych teren -> ekran), nawigacja.
# Kroki 4a–4c: znaki umowne z plików stylu QML wtyczki GUGiK (na razie dla 7 klas), ząbki na granicy rezerwatu.
# Krok A1 (według kryteriów z PDF): cały powiat – wszystkie pliki GML z wybranego folderu albo ZIP
#          (wczytywanie strumieniowe w pliku gml.py), proste kolory warstw, start na całym powiecie,
#          obiekty mniejsze niż piksel jako kropka, okno o zmiennym rozmiarze.
# Krok B1: indeks przestrzenny – siatka regularna (plik indeks.py), przełącznik "z indeksem / bez",
#          w pasku stanu czas wyboru obiektów, liczba sprawdzonych i narysowanych obiektów.
# Krok B2: panel warstw po lewej – klasy pogrupowane według kategorii (SW, SK, BU, PT…),
#          włączanie i wyłączanie, zmiana koloru i grubości linii.
# Krok B3: identyfikacja obiektu kliknięciem (algorytmy w pliku geometria.py): punkt w wielokącie
#          metodą półprostej, odległość punktu od odcinka z tolerancją w pikselach; okno z atrybutami.
# Krok C1: znaki umowne dla wszystkich klas z naszego pliku znaki/znaki.json (robi go qml_na_json.py
#          ze stylów wtyczki GUGiK); wielkości w mm mapy przeliczane na piksele według skali widoku,
#          linie przesunięte w bok, znaczki na liniach i w punktach (kształty proste; SVG w kroku C2).
# Krok C2: znaki punktowe z symboli SVG – qml_na_json.py zamienia każdy SVG na wielokąty i linie,
#          a tu skalujemy je do wielkości znaczka, obracamy (np. wzdłuż linii) i przesuwamy;
#          punkt zaczepienia (kotwica) ze stylu, np. krzyż przydrożny stoi podstawą na punkcie.
# Krok C3: wypełnienia poligonów wzorem – siatka znaczków (drzewka w lesie, krzyżyki na cmentarzu)
#          i kreskowanie (bagno); znaczek w środku poligonu (krzyż na kościele). Algorytmy w geometria.py:
#          przecięcia wielokąta z poziomą prostą, środek ciężkości, punkt na powierzchni.
# Krok C4: widoczność warstw zależna od skali jak w QGIS (min_skala i max_skala ze stylu), w panelu
#          na szaro klasy nierysowane w obecnej skali; obwódki linii (np. jezdni) zawsze widoczne,
#          mimo że tkinter rysuje tylko całymi pikselami.
# Krok D2: przycisk "Pomiar czasu" – te same widoki z indeksem i bez, tabela wyników i plik pomiary.txt;
#          w indeks.py planowanie zapytania (przy dużym widoku szybciej przejrzeć wszystkie obiekty).
# Krok E (zgodność z PDF): w prostych kolorach wszystkie poligony wypełnione (gminy, tereny chronione
#          i kompleksy jako tło, ich granice na wierzchu); przy znakach umownych budynki i obiekty punktowe
#          znikają od skali 1:50 001.
# Krok F: napisy ze stylów wtyczki (nazwy ulic, rzek, kanałów, zbiorników, miejscowości, szkół i kompleksów,
#          numery dróg, opisy wysokości, skróty budynków). Treść to wyrażenia QGIS liczone przez wyrazenia.py;
#          odcinki ulic łączone w całe ulice, napisy obrócone wzdłuż linii, bez nakładania się na siebie.

import os
import sys
import math
import time
import json
import platform
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog
from tkinter import colorchooser

import gml          # nasz plik gml.py – wczytywanie danych
import indeks       # nasz plik indeks.py – indeks przestrzenny (siatka regularna)
import geometria    # nasz plik geometria.py – punkt w wielokącie, odległość od odcinka
import wyrazenia    # nasz plik wyrazenia.py – treść napisów liczona z wyrażeń QGIS ze stylów wtyczki

# --- USTAWIENIA ---

FOLDER_PROJEKTU = os.path.dirname(os.path.abspath(__file__))
FOLDER_DANYCH = os.path.join(FOLDER_PROJEKTU, "dane")      # tu otwiera się okno wyboru folderu
FOLDER_ZNAKOW = os.path.join(FOLDER_PROJEKTU, "znaki")

# znaki umowne – nasz plik JSON zrobiony skryptem qml_na_json.py ze stylów wtyczki GUGiK
PLIK_ZNAKOW = os.path.join(FOLDER_ZNAKOW, "znaki.json")

# rozmiar mapy w pikselach (zmienia się razem z rozmiarem okna – patrz zmiana_rozmiaru)
SZEROKOSC = 900
WYSOKOSC = 650

# identyfikacja: kliknięcie trafia w linię albo punkt, jeśli jest bliżej niż tyle pikseli
TOLERANCJA_PIKSELI = 5
KOLOR_ZAZNACZENIA = "#ff00ff"

# --- PROSTE KOLORY (wariant podstawowy: każda warstwa ma stały kolor) ---
KOLORY_KATEGORII = {
    "PT": "#d9ead3",   # pokrycie terenu – jasna zieleń (niektóre klasy mają swój kolor, niżej)
    "SW": "#1f78b4",   # sieć wodna – niebieski
    "SK": "#8c564b",   # sieć komunikacyjna – brązowy
    "SU": "#9467bd",   # sieć uzbrojenia terenu – fioletowy
    "BU": "#d62728",   # budynki i budowle – czerwony
    "KU": "#ff7f0e",   # kompleksy użytkowania terenu – pomarańczowy
    "TC": "#2ca02c",   # tereny chronione – zielony
    "AD": "#a6a6a6",   # podział administracyjny – szary
    "OI": "#7f7f7f",   # inne obiekty – szary
    "RT": "#a0522d",   # rzeźba terenu – brązowy
}
KOLORY_KLAS = {        # wyjątki w pokryciu terenu, żeby las był zielony, a woda niebieska
    "PTLZ_A": "#8fc98f",   # lasy
    "PTWP_A": "#9ecae1",   # wody powierzchniowe
    "PTTR_A": "#e5f2d5",   # roślinność trawiasta
    "PTZB_A": "#ead9d9",   # zabudowa
    "PTUT_A": "#f0eac0",   # uprawy trwałe
    "PTRK_A": "#c7e0b4",   # roślinność krzewiasta
    "PTKM_A": "#dddddd",   # tereny pod drogami i torami
    "PTPL_A": "#e6e6e6",   # place
    "OIMK_A": "#b8d8d0",   # bagna i tereny podmokłe
    "OISZ_A": "#c9e0a8",   # szuwary
    "OIPR_P": "#4f8f3a",   # drzewa, źródła (obiekty przyrodnicze)
    "OIPR_L": "#4f8f3a",   # rzędy drzew, linie oddziałowe w lesie
}
# obszary, które nakładają się na pokrycie terenu (gminy, rezerwaty, kompleksy). Też są wypełnione
# (wymaganie z PDF: poligony jako wypełnione wielokąty z obrysem), ale leżą na samym spodzie, jak tło –
# inaczej zakryłyby resztę mapy. Ich granice dorysowujemy jeszcze raz na wierzchu pokrycia terenu.
OBSZARY_TLA = ["AD", "TC", "KU"]
# kolejność kategorii przy rysowaniu prostymi kolorami (pokrycie terenu na samym dole)
KOLEJNOSC_KATEGORII = ["PT", "KU", "TC", "AD", "RT", "SW", "SK", "SU", "BU", "OI"]


def ciemniejszy(kolor):
    """"#8fc98f" -> ten sam kolor, ale ciemniejszy (na obrys). Składowe R, G, B mnożymy przez 0,6."""
    r = int(kolor[1:3], 16)                       # dwa znaki szesnastkowe -> liczba 0–255
    g = int(kolor[3:5], 16)
    b = int(kolor[5:7], 16)
    return f"#{int(r * 0.6):02x}{int(g * 0.6):02x}{int(b * 0.6):02x}"


def ustawienia_domyslne(klasa):
    """Ustawienia warstwy (klasy) do rysowania prostymi kolorami. W kroku B2 będzie można je zmieniać."""
    kategoria = klasa[:2]
    kolor = KOLORY_KLAS.get(klasa, KOLORY_KATEGORII.get(kategoria, "#888888"))
    wypelnij = klasa.endswith("_A")                 # każdy poligon jest wypełniony
    obrys = kolor
    if wypelnij or klasa.endswith("_P"):
        obrys = ciemniejszy(kolor)
    return {"widoczna": True, "kolor": kolor, "obrys": obrys, "wypelnij": wypelnij, "grubosc": 1}


def miejsce_w_kolejnosci(klasa):
    """Klucz sortowania klas przy prostych kolorach: najpierw obszary tła (gminy, rezerwaty, kompleksy),
    potem pozostałe poligony, linie i punkty, a w każdej grupie według kategorii.
    Python porównuje takie trójki po kolei."""
    if klasa.endswith("_P"):
        grupa = 3
    elif klasa.endswith("_L"):
        grupa = 2
    elif klasa[:2] in OBSZARY_TLA:
        grupa = 0
    else:
        grupa = 1
    kategoria = klasa[:2]
    if kategoria in KOLEJNOSC_KATEGORII:
        numer = KOLEJNOSC_KATEGORII.index(kategoria)
    else:
        numer = len(KOLEJNOSC_KATEGORII)
    return (grupa, numer, klasa)


# --- ZNAKI UMOWNE (plik znaki.json) ---
# Plik robi skrypt qml_na_json.py ze stylów QML wtyczki GUGiK. Najważniejsza jest lista "warstwy":
# warstwy mapy od spodu do wierzchu; każda ma klasę, pole z kodem (kodKarto10k), filtr, skalę,
# przy której znika, i słownik "znaki": kod obiektu -> znak umowny złożony z warstw (wypełnienie, linia,
# znaczki...). Wszystkie wielkości są w milimetrach mapy w skali 1:10 000.

def wczytaj_plik_znakow():
    """Czyta znaki.json. Jeśli pliku nie ma, zwraca None (wtedy działają tylko proste kolory)."""
    if not os.path.exists(PLIK_ZNAKOW):
        return None
    with open(PLIK_ZNAKOW, encoding="utf-8") as plik:
        return json.load(plik)


def pasuje_do_filtra(obiekt, filtr):
    """Filtr warstwy, np. {"pole": "polozenie", "wartosci": ["na powierzchni gruntu"]}:
    obiekt pasuje, gdy wartość jego pola jest na liście. Brak filtra – pasuje każdy obiekt."""
    if filtr is None:
        return True
    return obiekt["atrybuty"].get(filtr["pole"]) in filtr["wartosci"]


def znak_obiektu(warstwa_mapy, obiekt):
    """Znak umowny dla obiektu według jego kodu (np. kodKarto10k = "0010_318_1"); None, jeśli kodu
    nie ma w tej warstwie. Warstwa bez pola kodu ma jeden znak "*" dla wszystkich obiektów."""
    if warstwa_mapy["pole"] is None:
        return warstwa_mapy["znaki"]["*"]
    return warstwa_mapy["znaki"].get(obiekt["atrybuty"].get(warstwa_mapy["pole"]))


def wartosc_z_pola(obiekt, wzor, domyslna):
    """Wielkość liczona z atrybutu obiektu, np. szerokość jezdni: mnożnik · szerokoscNawierzchni + dodatek.
    Gdy wzoru nie ma albo obiekt nie ma tego atrybutu – wartość domyślna ze stylu."""
    if wzor is None:
        return domyslna
    tekst = obiekt["atrybuty"].get(wzor["pole"])
    if tekst is None:
        return domyslna
    try:
        return float(tekst) * wzor["mnoznik"] + wzor["dodatek"]
    except ValueError:
        return domyslna


# PRZELICZANIE WSPÓŁRZĘDNYCH
# Widok mapy opisują trzy liczby:
#   skala  – ile pikseli przypada na 1 metr w terenie
#   x0, y0 – współrzędne terenowe lewego górnego rogu okienka
# To te same liczby, które QGIS zapisał w pliku .jgw przy eksporcie mapy.
widok = {"skala": 1.0, "x0": 0.0, "y0": 0.0}


def teren_na_ekran(x, y):
    """Zamienia współrzędne terenowe (metry, PUWG 1992) na piksele w okienku."""
    x_ekr = (x - widok["x0"]) * widok["skala"]
    y_ekr = (widok["y0"] - y) * widok["skala"]   # minus, bo na ekranie y rośnie w dół
    return x_ekr, y_ekr


def ekran_na_teren(x_ekr, y_ekr):
    """Odwrotnie: piksele w okienku -> współrzędne terenowe."""
    x = widok["x0"] + x_ekr / widok["skala"]
    y = widok["y0"] - y_ekr / widok["skala"]
    return x, y


def pokaz_prostokat(prostokat):
    """Ustawia widok tak, żeby podany prostokąt (x_min, y_min, x_max, y_max) zmieścił się w okienku.
    Skala jest jedna dla obu osi, więc mapa nie jest rozciągnięta."""
    x_min, y_min, x_max, y_max = prostokat
    skala_x = SZEROKOSC / max(x_max - x_min, 1)
    skala_y = WYSOKOSC / max(y_max - y_min, 1)
    widok["skala"] = min(skala_x, skala_y)        # mniejsza skala, żeby zmieściło się w obu kierunkach
    # środek prostokąta ma wypaść na środku okienka
    srodek_x = (x_min + x_max) / 2
    srodek_y = (y_min + y_max) / 2
    widok["x0"] = srodek_x - (SZEROKOSC / 2) / widok["skala"]
    widok["y0"] = srodek_y + (WYSOKOSC / 2) / widok["skala"]


def prostokaty_nachodza(a, b):
    """Sprawdza, czy dwa prostokąty (x_min, y_min, x_max, y_max) mają część wspólną.
    Nie nachodzą tylko wtedy, gdy jeden leży całkiem na lewo, na prawo, pod albo nad drugim."""
    if a[2] < b[0] or a[0] > b[2]:   # a całkiem na lewo albo na prawo od b
        return False
    if a[3] < b[1] or a[1] > b[3]:   # a całkiem pod albo nad b
        return False
    return True


# RYSOWANIE 

def lista_pikseli(wsp):
    """Zamienia współrzędne terenowe [x1, y1, x2, y2, ...] na płaską listę pikseli dla tkintera.
    Prosta generalizacja: pomija punkty, które na ekranie wypadłyby bliżej niż 1 piksel
    od poprzedniego (i tak nie byłoby ich widać, a rysowanie idzie dużo szybciej).
    Ostatni punkt zostawiamy zawsze, żeby pierścienie poligonów były domknięte.
    Wzór z teren_na_ekran wpisujemy tu bezpośrednio, bo ta funkcja liczy miliony punktów."""
    x0 = widok["x0"]
    y0 = widok["y0"]
    skala = widok["skala"]
    wynik = []
    ostatni_x = None
    ostatni_y = None
    n = len(wsp)
    for i in range(0, n, 2):
        x_ekr = (wsp[i] - x0) * skala
        y_ekr = (y0 - wsp[i + 1]) * skala
        if ostatni_x is None or i == n - 2 or abs(x_ekr - ostatni_x) >= 1 or abs(y_ekr - ostatni_y) >= 1:
            wynik.append(x_ekr)
            wynik.append(y_ekr)
            ostatni_x = x_ekr
            ostatni_y = y_ekr
    return wynik


def linie_obiektu(obiekt):
    """Łamane, po których rysujemy linię: dla linii jej części, dla poligonu wszystkie pierścienie."""
    if obiekt["typ"] == "linia":
        return obiekt["czesci"]
    linie = []
    if obiekt["typ"] == "poligon":
        for pierscienie in obiekt["czesci"]:
            for pierscien in pierscienie:
                linie.append(pierscien)
    return linie


def wybierz_widoczne(klasa, ekran, licz=True):
    """Obiekty klasy, których prostokąt otaczający nachodzi na widoczny fragment mapy.
    Z indeksem sprawdzamy tylko kandydatów z komórek siatki, które przecina okienko;
    bez indeksu – po kolei wszystkie obiekty klasy. Czas i liczbę sprawdzeń zapisujemy w statystyce.
    Czas mierzymy zegarem time.perf_counter() – jest dokładniejszy od time.time() przy krótkich odcinkach."""
    if klasa in wybrane_w_tym_rysowaniu:
        return wybrane_w_tym_rysowaniu[klasa]  # klasa z kilkoma stylami (np. jezdnie na/pod/nad gruntem) – już wybrana
    start = time.perf_counter()
    if uzyj_indeksu.get():
        do_sprawdzenia = indeks.kandydaci(indeks_przestrzenny[klasa], ekran)
    else:
        do_sprawdzenia = dane[klasa]
    widoczne = []
    for obiekt in do_sprawdzenia:
        if prostokaty_nachodza(obiekt["prostokat"], ekran):
            widoczne.append(obiekt)
    if licz:
        statystyka["sprawdzone"] += len(do_sprawdzenia)
        statystyka["czas_wyboru"] += time.perf_counter() - start
    wybrane_w_tym_rysowaniu[klasa] = widoczne
    return widoczne


def rysuj_jako_piksel(obiekt, kolor, zajete):
    """Obiekt mniejszy niż piksel rysujemy jako kropkę w miejscu jego prostokąta,
    a w jednym pikselu tylko raz – setki budynków w jednym miejscu dałyby i tak tę samą kropkę."""
    p = obiekt["prostokat"]
    x_ekr, y_ekr = teren_na_ekran(p[0], p[1])
    piksel = (int(x_ekr), int(y_ekr))
    if piksel in zajete:
        return
    zajete.add(piksel)
    canvas.create_rectangle(piksel[0], piksel[1], piksel[0] + 2, piksel[1] + 2, fill=kolor, outline="")


def rysuj_obiekt_prosto(obiekt, ust):
    """Wariant podstawowy: punkty jako kropki, linie jako linie, poligony jako wypełnione wielokąty z obrysem."""
    if obiekt["typ"] == "poligon":
        for i in range(len(obiekt["czesci"])):
            pierscienie = obiekt["czesci"][i]
            if ust["wypelnij"] and len(pierscienie) == 1:
                # poligon bez dziur: wypełnienie i obrys jednym wielokątem (najszybciej)
                piksele = lista_pikseli(pierscienie[0])
                if len(piksele) >= 6:
                    canvas.create_polygon(piksele, fill=ust["kolor"], outline=ust["obrys"], width=ust["grubosc"])
                continue
            if ust["wypelnij"]:
                # poligon z dziurami: wypełniamy ścieżkę z mostkami (gml.sciezka_z_dziurami), bez obrysu
                piksele = lista_pikseli(obiekt["sciezki"][i])
                if len(piksele) >= 6:
                    canvas.create_polygon(piksele, fill=ust["kolor"], outline="")
            for pierscien in pierscienie:          # obrysy osobno liniami, żeby nie było widać mostków
                piksele = lista_pikseli(pierscien)
                if len(piksele) >= 4:
                    canvas.create_line(piksele, fill=ust["obrys"], width=ust["grubosc"])
    elif obiekt["typ"] == "linia":
        for wsp in obiekt["czesci"]:
            piksele = lista_pikseli(wsp)
            if len(piksele) >= 4:
                canvas.create_line(piksele, fill=ust["kolor"], width=ust["grubosc"])
    else:
        for x, y in obiekt["czesci"]:
            x_ekr, y_ekr = teren_na_ekran(x, y)
            r = 1 + ust["grubosc"]                 # promień kropki rośnie razem z "grubością" z panelu
            canvas.create_oval(x_ekr - r, y_ekr - r, x_ekr + r, y_ekr + r, fill=ust["kolor"], outline=ust["obrys"])


def rysuj_klase_prosto(klasa, ekran):
    """Rysuje wszystkie widoczne obiekty jednej klasy jej stałym kolorem. Zwraca, ile obiektów narysowała."""
    ust = warstwy[klasa]
    skala = widok["skala"]
    punkty_jako_kropki = skala_mapy() > 50000      # przy małych skalach punkty to tylko kropki
    zajete = set()                     # piksele zajęte już przez małe obiekty tej klasy
    widoczne = wybierz_widoczne(klasa, ekran)
    for obiekt in widoczne:
        p = obiekt["prostokat"]
        if obiekt["typ"] == "punkt":
            if punkty_jako_kropki:
                rysuj_jako_piksel(obiekt, ust["kolor"], zajete)
            else:
                rysuj_obiekt_prosto(obiekt, ust)
        elif (p[2] - p[0]) * skala < 1 and (p[3] - p[1]) * skala < 1:
            rysuj_jako_piksel(obiekt, ust["kolor"], zajete)      # obiekt mniejszy niż piksel
        else:
            rysuj_obiekt_prosto(obiekt, ust)
    return len(widoczne)


def rysuj_obrysy_tla(ekran):
    """Granice obszarów tła (gmin, terenów chronionych, kompleksów) jeszcze raz, na wierzchu pokrycia terenu –
    ich wypełnienie leży na spodzie mapy, więc bez tego granic nie byłoby widać."""
    skala = widok["skala"]
    for klasa in kolejnosc_klas:
        ust = warstwy[klasa]
        if klasa[:2] not in OBSZARY_TLA or not klasa.endswith("_A") or not ust["widoczna"]:
            continue
        for obiekt in wybierz_widoczne(klasa, ekran):           # te same obiekty co przy wypełnieniu
            p = obiekt["prostokat"]
            if (p[2] - p[0]) * skala < 1 and (p[3] - p[1]) * skala < 1:
                continue                                         # mniejszy niż piksel – jest już kropką
            for pierscienie in obiekt["czesci"]:
                for pierscien in pierscienie:
                    piksele = lista_pikseli(pierscien)
                    if len(piksele) >= 4:
                        canvas.create_line(piksele, fill=ust["obrys"], width=ust["grubosc"])


def rysuj_prosto(ekran):
    """Wariant podstawowy: każda warstwa jednym kolorem, w kolejności: obszary tła (gminy, rezerwaty,
    kompleksy), pozostałe poligony, granice obszarów tła, linie, punkty."""
    narysowane = 0
    granice_tla = False                           # czy granice obszarów tła są już dorysowane
    for klasa in kolejnosc_klas:
        if not granice_tla and not klasa.endswith("_A"):
            rysuj_obrysy_tla(ekran)               # po ostatnim poligonie, przed liniami
            granice_tla = True
        if warstwy[klasa]["widoczna"]:
            narysowane += rysuj_klase_prosto(klasa, ekran)
    if not granice_tla:
        rysuj_obrysy_tla(ekran)                   # powiat bez linii i punktów (w praktyce się nie zdarza)
    return narysowane


# klasy, które przy obecnej skali są rysowane znakami umownymi (pozostałe panel pokazuje na szaro)
klasy_w_skali = set()
# obiekty wybrane do narysowania w bieżącym rysowaniu (klasa -> lista); czyścimy na początku rysuj()
wybrane_w_tym_rysowaniu = {}

# przelicznik milimetrów mapy na piksele – liczony raz na początku każdego rysowania (rysuj())
przelicznik = {"piksele_na_mm": 1.0}


def mm_na_piksele(mm):
    """Wielkości znaków w znaki.json są w milimetrach mapy w skali 1:10 000. Na ekranie:
    piksele = mm × (pikseli na 1 mm ekranu) × 10 000 / (mianownik skali widoku).
    Przy skali 1:10 000 znak ma więc dokładnie swój rozmiar, a przy przybliżaniu rośnie jak na mapie."""
    return mm * przelicznik["piksele_na_mm"]


def rysuj_wypelnienie(obiekt, w):
    """Warstwa "wypelnienie": kolor środka poligonu i jego kontur."""
    grubosc = mm_na_piksele(w["grubosc_konturu"])
    for i in range(len(obiekt["czesci"])):
        pierscienie = obiekt["czesci"][i]
        if w["kolor"] != "" and len(pierscienie) == 1:
            # poligon bez dziur: wypełnienie i kontur jednym wielokątem (najszybciej)
            piksele = lista_pikseli(pierscienie[0])
            if len(piksele) >= 6:
                canvas.create_polygon(piksele, fill=w["kolor"], outline=w["kontur"], width=grubosc)
            continue
        if w["kolor"] != "":
            # z dziurami: ścieżka z mostkami (gml.sciezka_z_dziurami), tkinter wypełnia regułą parzystości
            piksele = lista_pikseli(obiekt["sciezki"][i])
            if len(piksele) >= 6:
                canvas.create_polygon(piksele, fill=w["kolor"], outline="")
        if w["kontur"] != "":
            for pierscien in pierscienie:          # kontury osobno liniami, żeby nie było widać mostków
                piksele = lista_pikseli(pierscien)
                if len(piksele) >= 4:
                    canvas.create_line(piksele, fill=w["kontur"], width=grubosc)


def kreski_w_pikselach(kreski_mm):
    """Długości kresek i przerw z mm mapy na piksele – tkinter chce całych pikseli od 1 do 255."""
    if kreski_mm is None:
        return None
    kreski = []
    for dlugosc in kreski_mm:
        kreski.append(min(255, max(1, round(mm_na_piksele(dlugosc)))))
    return kreski


def grubosci_linii(obiekt, warstwy_znaku):
    """Grubości w pikselach warstw liniowych jednego znaku, np. jezdni: szeroka brązowa obwódka pod spodem
    i węższy biały środek na wierzchu. QGIS rysuje z wygładzaniem (ułamki piksela), a tkinter całymi pikselami,
    więc w 1:10 000 obwódka 2,5 px i środek 1,7 px dawały po zaokrągleniu "kropkowaną" drogę.
    Dlatego zaokrąglamy grubości do całych pikseli i pilnujemy, żeby każda szersza linia była o co najmniej
    2 px szersza od następnej węższej – wtedy z każdej strony zostaje 1 widoczny piksel obwódki.
    Dotyczy linii leżących na sobie (bez przesunięcia w bok). Zwraca: numer warstwy w znaku -> piksele."""
    linie = []
    for i in range(len(warstwy_znaku)):
        w = warstwy_znaku[i]
        if w["rodzaj"] == "linia" and w["kolor"] != "" and w["przesuniecie"] == 0 and "przesuniecie_z_pola" not in w:
            linie.append((mm_na_piksele(wartosc_z_pola(obiekt, w.get("grubosc_z_pola"), w["grubosc"])), i))
    wynik = {}
    if len(linie) < 2:
        return wynik                              # jedna linia – nie ma czego pilnować
    linie.sort()                                  # od najwęższej do najszerszej
    poprzednia = None                             # (grubość przed zaokrągleniem, po zaokrągleniu)
    for grubosc, i in linie:
        px = max(1, int(grubosc + 0.5))           # zaokrąglenie do całego piksela
        if poprzednia is not None:
            if grubosc > poprzednia[0]:
                px = max(px, poprzednia[1] + 2)   # szersza linia: min. 1 px z każdej strony
            else:
                px = poprzednia[1]                # tak samo gruba
        wynik[i] = px
        poprzednia = (grubosc, px)
    return wynik


def rysuj_linie_znaku(obiekt, w, grubosc_px=None):
    """Warstwa "linia": kolor, grubość (stała albo z atrybutu, np. szerokości jezdni), przerywanie
    i przesunięcie w bok (linia równoległa, np. pas wzdłuż granicy gminy). Dla poligonu – po brzegu.
    grubosc_px – grubość wyliczona już przez grubosci_linii (dla linii leżących na sobie)."""
    if w["kolor"] == "":
        return
    if grubosc_px is not None:
        grubosc = grubosc_px
    else:
        grubosc = mm_na_piksele(wartosc_z_pola(obiekt, w.get("grubosc_z_pola"), w["grubosc"]))
    przesuniecie = mm_na_piksele(wartosc_z_pola(obiekt, w.get("przesuniecie_z_pola"), w["przesuniecie"]))
    kreski = kreski_w_pikselach(w["kreski"])
    for wsp in linie_obiektu(obiekt):
        piksele = lista_pikseli(wsp)
        if len(piksele) < 4:
            continue
        if abs(przesuniecie) >= 0.5:              # przesunięcie mniejsze niż pół piksela i tak nie widać
            piksele = geometria.przesun_lamana(piksele, przesuniecie)
        canvas.create_line(piksele, fill=w["kolor"], width=grubosc, dash=kreski,
                           capstyle=w["koncowki"], joinstyle=w["narozniki"])


def punkt_znaczka(x, y, u, v, cos_k, sin_k):
    """Punkt (u, v) zapisany względem środka znaczka (oś v w dół) -> piksel ekranu po obrocie o kąt
    (cos_k, sin_k): zwykły obrót punktu wokół środka (x, y)."""
    return x + u * cos_k - v * sin_k, y + u * sin_k + v * cos_k


def punkty_symbolu(wsp, x, y, rozmiar, cos_k, sin_k):
    """Punkty symbolu SVG [u1, v1, u2, v2, ...] (względem środka, szerokość symbolu = 1) -> piksele ekranu:
    mnożymy przez rozmiar w pikselach (skalowanie), obracamy i przesuwamy do (x, y)."""
    wynik = []
    for i in range(0, len(wsp) - 1, 2):
        px, py = punkt_znaczka(x, y, wsp[i] * rozmiar, wsp[i + 1] * rozmiar, cos_k, sin_k)
        wynik.append(px)
        wynik.append(py)
    return wynik


def rysuj_symbol_svg(x, y, rozmiar, cos_k, sin_k, symbol):
    """Rysuje symbol SVG zamieniony przez qml_na_json.py na wielokąty (wypełnienia) i linie (kontury)."""
    for ksztalt in symbol["ksztalty"]:
        if "wielokat" in ksztalt:
            piksele = punkty_symbolu(ksztalt["wielokat"], x, y, rozmiar, cos_k, sin_k)
            canvas.create_polygon(piksele, fill=ksztalt["wypelnienie"], outline="")
        # kontur o grubości 0 (albo prawie 0 – pozostałość po eksporcie rysunku) w SVG znaczy "bez konturu",
        # tak jak w QGIS; bez tego np. drzewka w lesie miałyby dodatkową jasnozieloną kreskę
        if "linie" in ksztalt and ksztalt["grubosc"] > 0:
            grubosc = max(1, ksztalt["grubosc"] * rozmiar)     # bardzo cienkie kontury jako 1 piksel
            for linia in ksztalt["linie"]:
                piksele = punkty_symbolu(linia, x, y, rozmiar, cos_k, sin_k)
                if len(piksele) >= 4:
                    canvas.create_line(piksele, fill=ksztalt["kontur"], width=grubosc)


def rysuj_znaczek(x_ekr, y_ekr, kat, z, obiekt):
    """Rysuje znaczek w punkcie ekranu (x_ekr, y_ekr). kat – obrót w radianach (np. kierunek linii),
    do którego dodajemy kąt ze stylu. Kształty: kreska (line), kółko (circle), trójkąt (triangle)
    albo symbol SVG (z sekcji "svg" pliku znaki.json)."""
    if z["rodzaj"] not in ("znaczek", "znaczek_svg"):
        return
    rozmiar = mm_na_piksele(wartosc_z_pola(obiekt, z.get("rozmiar_z_pola"), z["rozmiar"]))
    if rozmiar < 1:
        return                                    # znaczek mniejszy niż piksel – nie rysujemy
    kat = kat + math.radians(z["kat"])            # w QGIS kąt rośnie zgodnie z ruchem wskazówek zegara
    cos_k = math.cos(kat)
    sin_k = math.sin(kat)
    # wymiary znaczka: symbol SVG ma swoją proporcję wysokość/szerokość, proste kształty są "kwadratowe"
    symbol = None
    wysokosc = rozmiar
    if z["rodzaj"] == "znaczek_svg":
        symbol = znaki["svg"].get(z["svg"])
        if symbol is not None:
            wysokosc = rozmiar * symbol["proporcja"]
    # punkt zaczepienia (kotwica): 0 = lewa/górna krawędź na punkcie, 1 = środek, 2 = prawa/dolna;
    # np. krzyż przydrożny stoi podstawą na punkcie, więc jego środek przesuwamy o pół wysokości w górę
    kotwica = z.get("kotwica", [1, 1])           # starszy znaki.json nie ma kotwicy – wtedy środek
    u = mm_na_piksele(z["przesuniecie"][0]) + (1 - kotwica[0]) * rozmiar / 2
    v = mm_na_piksele(z["przesuniecie"][1]) + (1 - kotwica[1]) * wysokosc / 2
    # przesunięcie znaczka obraca się razem z nim (dzięki temu ząbki są zawsze z tej samej strony linii)
    x, y = punkt_znaczka(x_ekr, y_ekr, u, v, cos_k, sin_k)
    r = rozmiar / 2
    if z["rodzaj"] == "znaczek_svg":
        if symbol is None:                        # symbolu nie udało się odczytać – kółko zastępcze
            canvas.create_oval(x - r / 2, y - r / 2, x + r / 2, y + r / 2, fill=z["kolor"], outline="")
        else:
            rysuj_symbol_svg(x, y, rozmiar, cos_k, sin_k, symbol)
        return
    kontur = z["kontur"]
    grubosc = max(1, mm_na_piksele(z["grubosc_konturu"]))
    if z["ksztalt"] == "line":                    # kreska pionowa w układzie znaczka
        x1, y1 = punkt_znaczka(x, y, 0, -r, cos_k, sin_k)
        x2, y2 = punkt_znaczka(x, y, 0, r, cos_k, sin_k)
        canvas.create_line(x1, y1, x2, y2, fill=kontur or z["kolor"], width=grubosc, capstyle="butt")
    elif z["ksztalt"] == "triangle":              # trójkąt ostrzem do góry w układzie znaczka
        wierzcholki = []
        for u, v in ((0, -r), (-r, r), (r, r)):
            px, py = punkt_znaczka(x, y, u, v, cos_k, sin_k)
            wierzcholki.append(px)
            wierzcholki.append(py)
        canvas.create_polygon(wierzcholki, fill=z["kolor"], outline=kontur, width=grubosc)
    else:                                         # circle i inne – kółko
        canvas.create_oval(x - r, y - r, x + r, y + r, fill=z["kolor"], outline=kontur, width=grubosc)


def kat_na_ekranie(kx, ky):
    """Kierunek (kx, ky) w terenie (oś y w górę) -> kąt na ekranie (oś y w dół), w radianach."""
    return math.atan2(-ky, kx)


def rysuj_znaczki_na_linii(obiekt, w):
    """Warstwa "znaczki_na_linii": znaczek co stały odstęp (np. ząbki na granicy rezerwatu co 40 m)
    albo na początku / końcu / w wierzchołkach linii. Znaczek obraca się zgodnie z kierunkiem linii."""
    odstep_px = mm_na_piksele(w["odstep"])
    if w["rozmieszczenie"] == "co_odstep" and odstep_px < 4:
        return                  # znaczki gęściej niż co 4 piksele zlałyby się w plamę – nie rysujemy
    ekran = widoczny_prostokat()
    z = w["znaczek"]
    for wsp in linie_obiektu(obiekt):
        if len(wsp) < 4:
            continue
        miejsca = []            # (x, y, kx, ky) w terenie
        if w["rozmieszczenie"] == "co_odstep":
            # mm mapy w skali 1:10 000 -> metry w terenie: 1 mm = 10 m
            miejsca = geometria.punkty_co_odstep(wsp, w["odstep"] * 10, w["przesuniecie_wzdluz"] * 10)
        else:
            for i in range(0, len(wsp) - 2, 2):
                if w["rozmieszczenie"] == "na_koncu" and i != len(wsp) - 4:
                    continue
                dl = math.sqrt((wsp[i + 2] - wsp[i]) ** 2 + (wsp[i + 3] - wsp[i + 1]) ** 2)
                if dl == 0:
                    continue
                kx = (wsp[i + 2] - wsp[i]) / dl
                ky = (wsp[i + 3] - wsp[i + 1]) / dl
                if w["rozmieszczenie"] == "na_koncu":
                    miejsca.append((wsp[i + 2], wsp[i + 3], kx, ky))
                else:
                    miejsca.append((wsp[i], wsp[i + 1], kx, ky))
                if w["rozmieszczenie"] == "na_poczatku":
                    break
        for x, y, kx, ky in miejsca:
            if x < ekran[0] or x > ekran[2] or y < ekran[1] or y > ekran[3]:
                continue                          # ten znaczek jest poza okienkiem
            kat = 0.0
            if w["obracaj"]:
                kat = kat_na_ekranie(kx, ky)
            x_ekr, y_ekr = teren_na_ekran(x, y)
            rysuj_znaczek(x_ekr, y_ekr, kat, z, obiekt)


def okno_ekranu(margines):
    """Prostokąt okienka mapy w pikselach, powiększony z każdej strony o margines
    (żeby znaczki, których środek jest tuż za brzegiem, nie były ucięte)."""
    return -margines, -margines, SZEROKOSC + margines, WYSOKOSC + margines


def poczatek_wzoru():
    """Punkt terenu (0, 0) przeliczony na ekran. W nim zaczepiamy siatki wzorów i kreskowań, dlatego przy
    przesuwaniu mapy wzór przesuwa się razem z terenem, a nie "pływa" po lesie."""
    return teren_na_ekran(0.0, 0.0)


def pierscienie_w_pikselach(pierscienie):
    """Pierścienie jednego poligonu (obwód i dziury) przeliczone na piksele ekranu."""
    wynik = []
    for pierscien in pierscienie:
        wynik.append(lista_pikseli(pierscien))
    return wynik


def rysuj_wzor_z_punktow(obiekt, w):
    """Warstwa "wzor_z_punktow" (drzewka w lesie, krzyżyki na cmentarzu, kropki w sadzie): znaczek
    w każdym punkcie siatki, który leży w poligonie (geometria.punkty_wzoru). Odstępy siatki są w mm mapy,
    więc przy przybliżaniu rosną razem z mapą – w terenie to zawsze te same metry (las: drzewko co 70 m)."""
    z = w["znaczek"]
    dx = mm_na_piksele(w["odstep_x"])
    dy = mm_na_piksele(w["odstep_y"])
    rozmiar = mm_na_piksele(z["rozmiar"])
    if dx < 5 or dy < 5 or rozmiar < 1:
        return      # znaczki gęściej niż co 5 pikseli albo mniejsze niż piksel – zlałyby się w plamę
    x0, y0 = poczatek_wzoru()
    x0 = x0 + mm_na_piksele(w["przesuniecie_x"])            # przesunięcie całego wzoru
    y0 = y0 + mm_na_piksele(w["przesuniecie_y"])
    okno = okno_ekranu(rozmiar)
    for pierscienie in obiekt["czesci"]:
        piksele = pierscienie_w_pikselach(pierscienie)
        punkty = geometria.punkty_wzoru(piksele, dx, dy, mm_na_piksele(w["przesuniecie_rzedow_x"]),
                                        mm_na_piksele(w["przesuniecie_rzedow_y"]), x0, y0, okno)
        for x, y in punkty:
            rysuj_znaczek(x, y, 0.0, z, obiekt)


def rysuj_kreskowanie(obiekt, w):
    """Warstwa "kreskowanie" (bagno, teren podmokły, amfiteatr): równoległe linie co stały odstęp pod danym
    kątem, obcięte do poligonu (geometria.odcinki_kreskowania), narysowane stylem linii ze stylu."""
    linia = w["linia"]
    odstep = mm_na_piksele(w["odstep"])
    if odstep < 3 or linia["kolor"] == "":
        return                                    # kreski co mniej niż 3 piksele dałyby jednolitą plamę
    grubosc = max(1, mm_na_piksele(linia["grubosc"]))
    kreski = kreski_w_pikselach(linia["kreski"])
    # przesunięcie w bok: całego kreskowania (ze stylu wypełnienia) i samej linii
    przesuniecie = mm_na_piksele(w.get("przesuniecie", 0.0) + linia["przesuniecie"])
    x0, y0 = poczatek_wzoru()
    okno = okno_ekranu(grubosc)
    for pierscienie in obiekt["czesci"]:
        piksele = pierscienie_w_pikselach(pierscienie)
        for x1, y1, x2, y2 in geometria.odcinki_kreskowania(piksele, odstep, w["kat"], przesuniecie, x0, y0, okno):
            canvas.create_line(x1, y1, x2, y2, fill=linia["kolor"], width=grubosc, dash=kreski,
                               capstyle=linia["koncowki"])


def rysuj_znaczek_w_srodku(obiekt, w):
    """Warstwa "znaczek_w_srodku" (krzyż na kościele, symbol stacji paliw, wiatrak): znaczek w środku
    ciężkości poligonu albo – gdy styl tak każe – w "punkcie na powierzchni", który na pewno leży w środku.
    Liczymy na współrzędnych terenowych (dokładnych), bo takich obiektów jest niewiele."""
    na_powierzchni = w.get("na_powierzchni", False)
    punkty = []                                   # (x, y) w terenie
    if w.get("w_kazdej_czesci", True) or len(obiekt["czesci"]) == 1:
        for pierscienie in obiekt["czesci"]:      # znaczek w każdej części obiektu wieloczęściowego
            if na_powierzchni:
                punkty.append(geometria.punkt_na_powierzchni(pierscienie))
            else:
                pole, x, y = geometria.srodek_ciezkosci(pierscienie)
                punkty.append((x, y))
    else:
        # jeden znaczek na cały obiekt: środki części uśrednione z wagami równymi ich polom
        suma_pol = 0.0
        suma_x = 0.0
        suma_y = 0.0
        najwieksza = None
        for pierscienie in obiekt["czesci"]:
            pole, x, y = geometria.srodek_ciezkosci(pierscienie)
            suma_pol += pole
            suma_x += pole * x
            suma_y += pole * y
            if najwieksza is None or pole > najwieksza[0]:
                najwieksza = (pole, pierscienie)
        if na_powierzchni or suma_pol == 0:
            punkty.append(geometria.punkt_na_powierzchni(najwieksza[1]))
        else:
            punkty.append((suma_x / suma_pol, suma_y / suma_pol))
    for x, y in punkty:
        x_ekr, y_ekr = teren_na_ekran(x, y)
        rysuj_znaczek(x_ekr, y_ekr, 0.0, w["znaczek"], obiekt)


def rysuj_warstwe_znaku(obiekt, w, grubosc_px=None):
    """Rysuje jedną warstwę znaku umownego dla jednego obiektu."""
    rodzaj = w["rodzaj"]
    if rodzaj == "wypelnienie" and obiekt["typ"] == "poligon":
        rysuj_wypelnienie(obiekt, w)
    elif rodzaj == "linia":
        rysuj_linie_znaku(obiekt, w, grubosc_px)
    elif rodzaj == "znaczki_na_linii":
        rysuj_znaczki_na_linii(obiekt, w)
    elif rodzaj in ("znaczek", "znaczek_svg") and obiekt["typ"] == "punkt":
        for x, y in obiekt["czesci"]:
            x_ekr, y_ekr = teren_na_ekran(x, y)
            rysuj_znaczek(x_ekr, y_ekr, 0.0, w, obiekt)
    elif rodzaj == "wzor_z_punktow" and obiekt["typ"] == "poligon":
        rysuj_wzor_z_punktow(obiekt, w)
    elif rodzaj == "kreskowanie" and obiekt["typ"] == "poligon":
        rysuj_kreskowanie(obiekt, w)
    elif rodzaj == "znaczek_w_srodku" and obiekt["typ"] == "poligon":
        rysuj_znaczek_w_srodku(obiekt, w)


def kolor_glowny(warstwy_znaku):
    """Najważniejszy kolor znaku – nim rysujemy kropkę, gdy obiekt jest mniejszy niż piksel."""
    for w in warstwy_znaku:
        if w.get("kolor"):
            return w["kolor"]
        if w.get("kontur"):
            return w["kontur"]
        if "znaczek" in w and w["znaczek"].get("kolor"):
            return w["znaczek"]["kolor"]
        if "linia" in w and w["linia"].get("kolor"):
            return w["linia"]["kolor"]
    return "#000000"


# Wymaganie z PDF: przy małych skalach wybrane warstwy, np. obiekty punktowe i budynki, są ukrywane.
# Style wtyczki chowają większość punktów od 1:10 001, ale budynki pokazują aż do 1:250 000 – dlatego
# dokładamy własny próg: od 1:50 001 nie rysujemy znakami żadnych budynków i budowli (BU) ani punktów (_P).
PROG_MALEJ_SKALI = 50000


def widoczna_w_skali(warstwa_mapy, skala_teraz):
    """Czy warstwa stylu jest widoczna przy tym mianowniku skali – ta sama zasada co w QGIS:
    widoczna, gdy max_skala <= mianownik < min_skala (brak wartości = bez ograniczenia).
    Np. min_skala 25 001: przy oddaleniu do 1:25 001 i dalej warstwa znika (szczegóły byłyby nieczytelne);
    max_skala 1000: napis znika przy przybliżeniu bardziej niż 1:1000."""
    if warstwa_mapy["min_skala"] is not None and skala_teraz >= warstwa_mapy["min_skala"]:
        return False
    if warstwa_mapy.get("max_skala") is not None and skala_teraz < warstwa_mapy["max_skala"]:
        return False
    klasa = warstwa_mapy["klasa"]
    if skala_teraz > PROG_MALEJ_SKALI and (klasa[:2] == "BU" or klasa.endswith("_P")):
        return False                              # nasz próg z wymagań (patrz PROG_MALEJ_SKALI)
    return True


def rysuj_znakami(ekran, skala_teraz):
    """Rysuje mapę znakami umownymi z pliku znaki.json, warstwa po warstwie od spodu do wierzchu.
    Klasy, których wtyczka nie rysuje (np. same napisy), tu też nie są rysowane."""
    skala = widok["skala"]
    punkty_jako_kropki = skala_teraz > 50000
    narysowane = 0
    for warstwa_mapy in znaki["warstwy"]:
        klasa = warstwa_mapy["klasa"]
        if klasa not in dane:
            continue
        if not widoczna_w_skali(warstwa_mapy, skala_teraz):
            continue                              # w tej skali tej warstwy nie pokazujemy (jak QGIS)
        klasy_w_skali.add(klasa)                  # do panelu warstw: ta klasa jest rysowana w tej skali
        if not warstwy[klasa]["widoczna"]:
            continue
        do_rysowania = []                         # pary (obiekt, warstwy jego znaku)
        zajete = set()
        for obiekt in wybierz_widoczne(klasa, ekran):
            if not pasuje_do_filtra(obiekt, warstwa_mapy["filtr"]):
                continue
            znak = znak_obiektu(warstwa_mapy, obiekt)
            if znak is None:
                continue                          # obiekt bez kodu z tej warstwy – nie rysujemy
            p = obiekt["prostokat"]
            maly = (p[2] - p[0]) * skala < 1 and (p[3] - p[1]) * skala < 1
            if (obiekt["typ"] == "punkt" and punkty_jako_kropki) or (obiekt["typ"] != "punkt" and maly):
                rysuj_jako_piksel(obiekt, kolor_glowny(znak["warstwy"]), zajete)
                narysowane += 1
            else:
                do_rysowania.append((obiekt, znak["warstwy"], grubosci_linii(obiekt, znak["warstwy"])))
        # Rysujemy "przebiegami" (w QGIS: poziomy symboli): najpierw warstwy z przebiegu 0
        # wszystkich obiektów, potem z przebiegu 1 itd. Dzięki temu brązowe obwódki wszystkich
        # jezdni leżą pod białymi środkami i na skrzyżowaniach drogi ładnie się łączą.
        for przebieg in warstwa_mapy["przebiegi"]:
            for obiekt, warstwy_znaku, grubosci in do_rysowania:
                for i in range(len(warstwy_znaku)):
                    w = warstwy_znaku[i]
                    if w["przebieg"] == przebieg:
                        rysuj_warstwe_znaku(obiekt, w, grubosci.get(i))
        narysowane += len(do_rysowania)
    return narysowane


def rysuj_nazwy_miejscowosci(ekran, skala_teraz):
    """Nazwy miejscowości (klasa OT_ADMS_P) w prostych kolorach – tylko w skalach większych niż 1:60 000,
    bo przy całym powiecie 250 napisów zlałoby się w jedną plamę. Przy znakach umownych napisy (także nazwy
    miejscowości) rysuje rysuj_napisy według stylów wtyczki."""
    if "ADMS_P" not in dane or skala_teraz > 60000:
        return
    klasy_w_skali.add("ADMS_P")
    if not warstwy["ADMS_P"]["widoczna"]:
        return
    for obiekt in wybierz_widoczne("ADMS_P", ekran, licz=False):     # napisów nie liczymy w statystyce
        nazwa = obiekt["atrybuty"].get("nazwa")
        if nazwa:
            x, y = obiekt["czesci"][0]
            x_ekr, y_ekr = teren_na_ekran(x, y)
            canvas.create_text(x_ekr, y_ekr - 10, text=nazwa, font=("Arial", 10, "bold"))


# --- NAPISY ZE STYLÓW WTYCZKI (krok F) ---
# Plik znaki.json ma listę "napisy": dla każdej warstwy napisów klasa, filtr, treść (drzewo wyrażenia QGIS,
# liczone przez wyrazenia.py), czcionka i jej wielkość w mm mapy, obwódka, sposób rozmieszczenia i zakres skal.
# Rysujemy je na samym wierzchu, po wszystkich znakach. Kolejność: od najważniejszych (priorytet ze stylu),
# a każdy napis, który nachodziłby na już postawiony, pomijamy – chyba że styl każe pokazać go zawsze.

MIN_PIKSELI_NAPISU = 4          # napis mniejszy niż tyle pikseli byłby nieczytelny – nie rysujemy go
MAX_PIKSELI_NAPISU = 200        # przy ogromnym przybliżeniu (1:100) napis zasłoniłby cały ekran – też nie rysujemy

czcionki = {}                   # (rodzina, piksele, pogrubienie, kursywa) -> (opis dla tkintera, obiekt Font)
wymiary_tekstow = {}            # (czcionka, tekst) -> (szerokość, wysokość) w pikselach
teksty_napisow = {}             # (numer napisu, id obiektu) -> treść napisu (liczymy raz)
zajete_miejsca = {}             # komórka ekranu -> rogi postawionych napisów (do sprawdzania nakładania)
ROZMIAR_KOMORKI_NAPISOW = 64    # piksele


def czcionka_napisu(napis, piksele):
    """Czcionka tkintera dla napisu. Ujemny rozmiar to w tkinterze piksele (a nie punkty), dzięki temu
    wielkość z mm mapy przeliczamy wprost na piksele, jak wszystkie inne znaki."""
    klucz = (napis["czcionka"], piksele, napis["pogrubienie"], napis["kursywa"])
    if klucz not in czcionki:
        styl = ("bold " if napis["pogrubienie"] else "") + ("italic" if napis["kursywa"] else "")
        opis = (napis["czcionka"], -piksele, styl.strip() or "normal")
        font = tkfont.Font(root=okno, family=napis["czcionka"], size=-piksele,
                           weight="bold" if napis["pogrubienie"] else "normal",
                           slant="italic" if napis["kursywa"] else "roman")
        czcionki[klucz] = (opis, font, klucz)
    return czcionki[klucz]


def wymiary_tekstu(tekst, czcionka):
    """Szerokość i wysokość napisu w pikselach (napis może mieć kilka wierszy)."""
    klucz = (czcionka[2], tekst)
    if klucz not in wymiary_tekstow:
        if len(wymiary_tekstow) > 100000:
            wymiary_tekstow.clear()                        # żeby przy długim przeglądaniu pamięć nie rosła bez końca
        wiersze = tekst.split("\n")
        szerokosc = max(czcionka[1].measure(w) for w in wiersze)
        wysokosc = czcionka[1].metrics("linespace") * len(wiersze)
        wymiary_tekstow[klucz] = (szerokosc, wysokosc)
    return wymiary_tekstow[klucz]


def tresc_napisu(napis, obiekt):
    """Treść napisu dla obiektu albo None (obiekt nie pasuje do filtra albo wyrażenie daje pusty napis).
    Wyrażenie liczymy raz na obiekt – przy następnym rysowaniu bierzemy wynik ze słownika."""
    klucz = (napis["nr"], id(obiekt))
    if klucz not in teksty_napisow:
        tekst = None
        cel = obiekt
        if napis["laczenie_linii"] and obiekt["typ"] == "linia":
            # Styl nazw ulic pokazuje nazwę tylko wtedy, gdy zmieści się na linii: 9 m na literę < length($geometry).
            # W BDOT10k ulica to wiele krótkich odcinków między skrzyżowaniami, a odcinki z tą samą nazwą i tak
            # łączymy w całą ulicę (patrz rysuj_napisy). Dlatego ten warunek sprawdzamy dokładniej przy stawianiu
            # napisu: mierzymy szerokość napisu w pikselach i długość całej ulicy na ekranie (napis_wzdluz_linii).
            cel = {"typ": "linia", "czesci": obiekt["czesci"], "atrybuty": obiekt["atrybuty"], "dlugosc": float("inf")}
        if ((napis["filtr"] is None or wyrazenia.prawda(wyrazenia.oblicz(napis["filtr"], cel))) and
                ("filtr_reguly" not in napis or wyrazenia.prawda(wyrazenia.oblicz(napis["filtr_reguly"], cel)))):
            tekst = wyrazenia.tekst_napisu(napis["tresc"], cel, napis.get("miejsca_po_przecinku"))
            if tekst is not None and napis["wielkie_litery"]:
                tekst = tekst.upper()
        teksty_napisow[klucz] = tekst
    return teksty_napisow[klucz]


def rogi_napisu(cx, cy, kat, szerokosc, wysokosc, margines=1.0):
    """Cztery rogi prostokąta napisu o środku (cx, cy), obróconego o kat stopni (przeciwnie do ruchu wskazówek
    zegara, jak w tkinterze). u – kierunek tekstu, g – "do góry" napisu (oś y ekranu rośnie w dół)."""
    a = math.radians(kat)
    ux, uy = math.cos(a), -math.sin(a)
    gx, gy = -math.sin(a), -math.cos(a)
    pw = szerokosc / 2 + margines
    ph = wysokosc / 2 + margines
    return [(cx - ux * pw + gx * ph, cy - uy * pw + gy * ph), (cx + ux * pw + gx * ph, cy + uy * pw + gy * ph),
            (cx + ux * pw - gx * ph, cy + uy * pw - gy * ph), (cx - ux * pw - gx * ph, cy - uy * pw - gy * ph)]


def komorki_rogow(rogi):
    """Komórki siatki ekranu (64 × 64 px), na które nachodzi prostokąt otaczający rogi – ta sama idea co indeks
    przestrzenny mapy: nowy napis porównujemy tylko z napisami z tych samych komórek, a nie ze wszystkimi."""
    xs = [p[0] for p in rogi]
    ys = [p[1] for p in rogi]
    r = ROZMIAR_KOMORKI_NAPISOW
    for k in range(int(min(xs) // r), int(max(xs) // r) + 1):
        for w in range(int(min(ys) // r), int(max(ys) // r) + 1):
            yield (k, w)


def miejsce_wolne(rogi):
    """Czy napis o tych rogach nie nachodzi na żaden postawiony wcześniej (twierdzenie o osi rozdzielającej)."""
    sprawdzone = set()
    for komorka in komorki_rogow(rogi):
        for inne in zajete_miejsca.get(komorka, []):
            if id(inne) in sprawdzone:
                continue
            sprawdzone.add(id(inne))
            if geometria.prostokaty_obrocone_nachodza(rogi, inne):
                return False
    return True


def zajmij_miejsce(rogi):
    for komorka in komorki_rogow(rogi):
        zajete_miejsca.setdefault(komorka, []).append(rogi)


def postaw_napis(tekst, cx, cy, kat, napis, czcionka, szerokosc, wysokosc):
    """Stawia napis, jeśli jest miejsce (albo styl każe pokazać go zawsze). Zwraca True, gdy postawiony.
    Obwódka (biała "aureola" wokół liter, żeby napis był czytelny na mapie): tkinter jej nie ma, więc rysujemy
    tekst kilka razy w kolorze obwódki, przesunięty o jej grubość w 8 kierunkach, a na końcu właściwy tekst."""
    rogi = rogi_napisu(cx, cy, kat, szerokosc, wysokosc)
    if not napis["zawsze"] and not miejsce_wolne(rogi):
        return False
    zajmij_miejsce(rogi)
    tlo = napis.get("tlo")
    if tlo is not None:                                   # tabliczka pod napisem (np. numer drogi)
        m = mm_na_piksele(tlo["margines"])
        ramka = rogi_napisu(cx, cy, kat, szerokosc, wysokosc, margines=m)
        punkty = [w for p in ramka for w in p]
        canvas.create_polygon(punkty, fill=tlo["kolor"], outline=tlo["kontur"],
                              width=max(1, mm_na_piksele(tlo["grubosc_konturu"])))
    obwodka = napis.get("obwodka")
    if obwodka is not None:
        r = min(3, max(1, round(mm_na_piksele(obwodka["grubosc"]))))
        for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (r, r), (r, -r), (-r, r), (-r, -r)):
            canvas.create_text(cx + dx, cy + dy, text=tekst, font=czcionka[0], fill=obwodka["kolor"],
                               angle=kat, justify="center")
    canvas.create_text(cx, cy, text=tekst, font=czcionka[0], fill=napis["kolor"], angle=kat, justify="center")
    return True


def czytelny_kat(dx, dy):
    """Kąt napisu (w stopniach, przeciwnie do ruchu wskazówek zegara) dla kierunku (dx, dy) na ekranie,
    obrócony tak, żeby napis nie był do góry nogami: wynik zawsze w przedziale (−90°, 90°]."""
    kat = math.degrees(math.atan2(-dy, dx))
    if kat > 90:
        kat -= 180
    elif kat <= -90:
        kat += 180
    return kat


def napis_wzdluz_linii(kawalki, tekst, napis, czcionka, szerokosc, wysokosc):
    """Napis wzdłuż linii (ulica, rzeka): na najdłuższym widocznym kawałku, w miejscu, gdzie linia jest
    na tyle prosta, że napis pisany prosto się na niej mieści (sprawdzamy odchylenie linii od cięciwy).
    Najpierw próbujemy środek linii, potem miejsca bliżej końców. Styl może kazać pisać nad linią albo pod nią
    i powtarzać napis co pewien odstęp (długie rzeki). Zwraca liczbę postawionych napisów."""
    odstep = mm_na_piksele(napis["odleglosc"])
    powtarzaj = mm_na_piksele(napis["powtarzaj_co"])
    tolerancja = max(2.0, wysokosc * 0.35)
    postawione = 0
    for wsp in sorted(kawalki, key=geometria.dlugosc_lamanej, reverse=True):
        dlugosc = geometria.dlugosc_lamanej(wsp)
        if dlugosc < szerokosc + 4:
            break                                          # napis nie mieści się na linii (kolejne są krótsze)
        if powtarzaj > szerokosc and dlugosc > powtarzaj:
            miejsca = []
            s = powtarzaj / 2
            while s < dlugosc:
                miejsca.append([s])
                s += powtarzaj
        else:
            miejsca = [[dlugosc * 0.5, dlugosc * 0.35, dlugosc * 0.65, dlugosc * 0.2, dlugosc * 0.8]]
        for proby in miejsca:                              # przy powtarzaniu: każde miejsce osobno
            for s in proby:
                s = min(max(s, szerokosc / 2 + 1), dlugosc - szerokosc / 2 - 1)
                if geometria.odchylenie_od_cieciwy(wsp, s - szerokosc / 2, s + szerokosc / 2) > tolerancja:
                    continue                               # za ostry zakręt na prosty napis
                ax, ay = geometria.punkt_na_lamanej(wsp, s - szerokosc / 2)
                bx, by = geometria.punkt_na_lamanej(wsp, s + szerokosc / 2)
                kat = czytelny_kat(bx - ax, by - ay)
                gx = -math.sin(math.radians(kat))          # kierunek "do góry" napisu
                gy = -math.cos(math.radians(kat))
                postawiony = False
                for strona in napis["wzgledem_linii"]:
                    przesuniecie = {"na": 0.0, "nad": wysokosc / 2 + odstep, "pod": -(wysokosc / 2 + odstep)}[strona]
                    cx = (ax + bx) / 2 + gx * przesuniecie
                    cy = (ay + by) / 2 + gy * przesuniecie
                    if postaw_napis(tekst, cx, cy, kat, napis, czcionka, szerokosc, wysokosc):
                        postawiony = True
                        break
                if postawiony:
                    postawione += 1
                    break
        if postawione > 0 and powtarzaj == 0:
            break                                          # bez powtarzania – jeden napis na linię
    return postawione


def napis_przy_punkcie(x, y, tekst, napis, czcionka, szerokosc, wysokosc, obszar=False):
    """Napis przy punkcie albo w środku obszaru. "wokol_punktu": kolejno próbujemy 8 miejsc wokół punktu
    (prawo-góra, lewo-góra, prawo-dół...), jak kartograf; "na_punkcie" i środek obszaru: napis wyśrodkowany,
    przesunięty według "ćwiartki" i przesunięcia ze stylu."""
    if napis["rozmieszczenie"] == "wokol_punktu" and not obszar:
        r = mm_na_piksele(napis["odleglosc"]) + 3
        for sx, sy in ((1, -1), (-1, -1), (1, 1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1)):
            cx = x + sx * (r + szerokosc / 2)
            cy = y + sy * (r + wysokosc / 2)
            if postaw_napis(tekst, cx, cy, 0.0, napis, czcionka, szerokosc, wysokosc):
                return 1
        return 0
    kolumna = napis["cwiartka"] % 3 - 1                     # -1 lewo, 0 środek, 1 prawo
    wiersz = napis["cwiartka"] // 3 - 1                     # -1 góra, 0 środek, 1 dół
    cx = x + kolumna * szerokosc / 2 + mm_na_piksele(napis["przesuniecie"][0])
    cy = y + wiersz * wysokosc / 2 + mm_na_piksele(napis["przesuniecie"][1])
    return 1 if postaw_napis(tekst, cx, cy, 0.0, napis, czcionka, szerokosc, wysokosc) else 0


def miejsce_w_obszarze(obiekt, okno_px, na_powierzchni):
    """Punkt na napis w obszarze: liczymy go dla WIDOCZNEJ części obszaru (przyciętej do okna algorytmem
    Sutherlanda–Hodgmana), bo środek wielkiego jeziora czy kompleksu może leżeć daleko poza ekranem.
    Dla obiektu wieloczęściowego bierzemy największą widoczną część. Zwraca (x, y) w pikselach albo None."""
    najlepszy = None
    for pierscienie in obiekt["czesci"]:
        obwod = geometria.przytnij_wielokat(lista_pikseli(pierscienie[0]), okno_px)
        if len(obwod) < 8:
            continue                                       # ta część jest poza oknem
        przyciete = [obwod]
        for dziura in pierscienie[1:]:
            piksele = geometria.przytnij_wielokat(lista_pikseli(dziura), okno_px)
            if len(piksele) >= 8:
                przyciete.append(piksele)
        pole, x, y = geometria.srodek_ciezkosci(przyciete)
        if na_powierzchni or not geometria.punkt_w_wielokacie(x, y, przyciete):
            x, y = geometria.punkt_na_powierzchni(przyciete)   # środek ciężkości poza obszarem (np. litera C)
        if najlepszy is None or pole > najlepszy[0]:
            najlepszy = (pole, x, y)
    if najlepszy is None:
        return None
    return najlepszy[1], najlepszy[2]


def napis_widoczny_w_skali(napis, skala_teraz):
    if napis["min_skala"] is not None and skala_teraz >= napis["min_skala"]:
        return False
    if napis["max_skala"] is not None and skala_teraz < napis["max_skala"]:
        return False
    return True


def rysuj_napisy(ekran, skala_teraz):
    """Wszystkie napisy ze stylów wtyczki. Zwraca liczbę postawionych napisów."""
    zajete_miejsca.clear()
    if znaki is None or not pokaz_napisy.get():
        return 0
    okno_px = (0, 0, SZEROKOSC, WYSOKOSC)
    postawione = 0
    for napis in napisy_wedlug_priorytetu:
        klasa = napis["klasa"]
        if klasa not in dane or not napis_widoczny_w_skali(napis, skala_teraz):
            continue
        piksele = round(mm_na_piksele(napis["rozmiar"]))
        if piksele < MIN_PIKSELI_NAPISU or piksele > MAX_PIKSELI_NAPISU:
            continue                                       # w tej skali napis byłby nieczytelny
        klasy_w_skali.add(klasa)
        if not warstwy[klasa]["widoczna"]:
            continue
        czcionka = czcionka_napisu(napis, piksele)
        if napis["laczenie_linii"]:
            grupy = {}                                     # treść napisu -> łamane z tą treścią
        for obiekt in wybierz_widoczne(klasa, ekran):
            tekst = tresc_napisu(napis, obiekt)
            if tekst is None:
                continue
            if obiekt["typ"] == "linia" and napis["laczenie_linii"]:
                grupy.setdefault(tekst, []).extend(obiekt["czesci"])
                continue
            szerokosc, wysokosc = wymiary_tekstu(tekst, czcionka)
            if obiekt["typ"] == "linia":
                kawalki = []
                for wsp in obiekt["czesci"]:
                    kawalki.extend(geometria.przytnij_lamana(lista_pikseli(wsp), okno_px))
                if napis["rozmieszczenie"] == "wzdluz_linii":
                    postawione += napis_wzdluz_linii(kawalki, tekst, napis, czcionka, szerokosc, wysokosc)
                elif len(kawalki) > 0:                     # napis poziomo nad środkiem linii (np. opis skarpy)
                    wsp = max(kawalki, key=geometria.dlugosc_lamanej)
                    x, y = geometria.punkt_na_lamanej(wsp, geometria.dlugosc_lamanej(wsp) / 2)
                    y -= wysokosc / 2 + mm_na_piksele(napis["odleglosc"])
                    postawione += 1 if postaw_napis(tekst, x, y, 0.0, napis, czcionka, szerokosc, wysokosc) else 0
            elif obiekt["typ"] == "poligon":
                miejsce = miejsce_w_obszarze(obiekt, okno_px,
                                             napis["punkt_na_powierzchni"] or napis["rozmieszczenie"] == "poziomo")
                if miejsce is not None:
                    postawione += napis_przy_punkcie(miejsce[0], miejsce[1], tekst, napis, czcionka,
                                                     szerokosc, wysokosc, obszar=True)
            else:
                for x, y in obiekt["czesci"]:
                    x_ekr, y_ekr = teren_na_ekran(x, y)
                    if 0 <= x_ekr <= SZEROKOSC and 0 <= y_ekr <= WYSOKOSC:
                        postawione += napis_przy_punkcie(x_ekr, y_ekr, tekst, napis, czcionka, szerokosc, wysokosc)
        if napis["laczenie_linii"]:
            # odcinki z tą samą nazwą (np. jednej ulicy) łączymy w całe linie i dopiero na nich stawiamy napis
            for tekst, lamane in grupy.items():
                szerokosc, wysokosc = wymiary_tekstu(tekst, czcionka)
                for linia in geometria.polacz_linie(lamane):
                    kawalki = geometria.przytnij_lamana(lista_pikseli(linia), okno_px)
                    postawione += napis_wzdluz_linii(kawalki, tekst, napis, czcionka, szerokosc, wysokosc)
    return postawione


def przygotuj_napisy():
    """Raz po wczytaniu znaki.json: numerujemy napisy i układamy je od najważniejszych
    (wyższy priorytet ze stylu, a przy równym – kolejność warstw napisów we wtyczce)."""
    if znaki is None:
        return []
    lista = znaki.get("napisy", [])
    for nr, napis in enumerate(lista):
        napis["nr"] = nr
    return sorted(lista, key=lambda n: (-n["priorytet"], n["kolejnosc"]))


def widoczny_prostokat():
    """Prostokąt terenu, który aktualnie widać w okienku (x_min, y_min, x_max, y_max)."""
    x_min, y_max = ekran_na_teren(0, 0)                    # lewy górny róg okienka
    x_max, y_min = ekran_na_teren(SZEROKOSC, WYSOKOSC)     # prawy dolny róg okienka
    return x_min, y_min, x_max, y_max


def rysuj():
    """Czyści okienko i rysuje mapę: prostymi kolorami albo znakami umownymi (przełącznik u góry).
    W prawym dolnym rogu pokazujemy: ile obiektów sprawdzono i w jakim czasie (tu widać działanie
    indeksu), ile narysowano i ile trwało całe rysowanie."""
    if wczytywanie["trwa"] or len(dane) == 0:
        return
    statystyka["sprawdzone"] = 0
    statystyka["czas_wyboru"] = 0.0
    start = time.perf_counter()
    canvas.delete("all")
    klasy_w_skali.clear()
    wybrane_w_tym_rysowaniu.clear()
    ekran = widoczny_prostokat()
    skala_teraz = skala_mapy()
    if znaki is not None:
        przelicznik["piksele_na_mm"] = canvas.winfo_fpixels("1m") * znaki["skala_odniesienia"] / skala_teraz
    napisow = 0
    if znaki_umowne.get() and znaki is not None:
        narysowane = rysuj_znakami(ekran, skala_teraz)
        napisow = rysuj_napisy(ekran, skala_teraz)        # napisy ze stylów wtyczki, na samym wierzchu
    else:
        narysowane = rysuj_prosto(ekran)
        rysuj_nazwy_miejscowosci(ekran, skala_teraz)      # w prostych kolorach – same nazwy miejscowości
    rysuj_zaznaczenie()
    czas = time.perf_counter() - start
    statystyka["narysowane"] = narysowane
    statystyka["czas_rysowania"] = czas
    if znaki_umowne.get() and znaki is not None:
        oznacz_warstwy_w_skali(klasy_w_skali)
    else:
        oznacz_warstwy_w_skali(None)              # proste kolory: rysujemy wszystkie klasy
    if uzyj_indeksu.get():
        sposob = "z indeksem"
    else:
        sposob = "bez indeksu"
    tekst = (f"{sposob}: sprawdzono {statystyka['sprawdzone']:,} obiektów ({statystyka['czas_wyboru']:.3f} s),"
             f" narysowano {narysowane:,} obiektów w {czas:.2f} s")
    tekst = tekst.replace(",", " ")                 # spacja jako separator tysięcy (166 908)
    if znaki_umowne.get() and znaki is not None and pokaz_napisy.get():
        tekst = tekst + f", napisów: {liczba(napisow)}"
    pasek_rysowania.config(text=tekst)


# --- NAWIGACJA ---

def zoom(x_ekr, y_ekr, mnoznik):
    """Przybliża (mnoznik > 1) albo oddala (mnoznik < 1) mapę tak,
    żeby punkt terenu pod kursorem został w tym samym miejscu ekranu."""
    nowa_skala = widok["skala"] * mnoznik
    if nowa_skala < 0.002 or nowa_skala > 50:     # nie pozwalamy oddalić/przybliżyć w nieskończoność
        return
    x, y = ekran_na_teren(x_ekr, y_ekr)           # jaki punkt terenu jest teraz pod kursorem
    widok["skala"] = nowa_skala
    # przesuwamy widok tak, żeby ten sam punkt terenu wypadł znowu pod kursorem
    # (to po prostu wzór teren_na_ekran rozwiązany względem x0 i y0)
    widok["x0"] = x - x_ekr / widok["skala"]
    widok["y0"] = y + y_ekr / widok["skala"]
    rysuj()
    pokaz_status(x_ekr, y_ekr)


def kolko_myszy(event):
    """Kółko myszy: nad mapą przybliża i oddala, nad panelem warstw przewija listę.
    Windows podaje event.delta (+120 / -120), Linux – przyciski 4 i 5."""
    if pomiar_trwa["tak"]:
        return                                    # w trakcie pomiaru czasu widoku nie zmieniamy
    do_gory = event.delta > 0 or event.num == 4
    if event.widget == canvas:
        if do_gory:
            zoom(event.x, event.y, 1.25)
        else:
            zoom(event.x, event.y, 0.8)
    elif str(event.widget).startswith(str(panel)):
        # nazwa widżetu w tkinterze to ścieżka jak w folderach, np. ".!frame2.!canvas.!frame.!checkbutton3";
        # jeśli zaczyna się od nazwy panelu, to myszka jest nad panelem
        if do_gory:
            panel_canvas.yview_scroll(-2, "units")
        else:
            panel_canvas.yview_scroll(2, "units")


# gdzie ostatnio była myszka podczas przeciągania
przeciaganie = {"x": 0, "y": 0, "start_x": 0, "start_y": 0}


def wcisniecie(event):
    if pomiar_trwa["tak"]:
        return
    przeciaganie["x"] = event.x
    przeciaganie["y"] = event.y
    przeciaganie["start_x"] = event.x             # gdzie przycisk został wciśnięty
    przeciaganie["start_y"] = event.y


def ciagniecie(event):
    if pomiar_trwa["tak"]:
        return
    dx = event.x - przeciaganie["x"]              # o ile pikseli przesunęła się myszka
    dy = event.y - przeciaganie["y"]
    canvas.move("all", dx, dy)                    # szybko przesuwamy to, co już jest narysowane
    widok["x0"] = widok["x0"] - dx / widok["skala"]   # mapa w prawo = patrzymy bardziej na zachód
    widok["y0"] = widok["y0"] + dy / widok["skala"]   # mapa w dół = patrzymy bardziej na północ
    przeciaganie["x"] = event.x
    przeciaganie["y"] = event.y
    pokaz_status(event.x, event.y)


def puszczenie(event):
    """Puszczenie przycisku: jeśli myszka prawie się nie ruszyła, to było kliknięcie – identyfikujemy obiekt;
    jeśli była przeciągana – rysujemy mapę od nowa, żeby dorysować to, co wjechało na ekran.
    W trakcie przeciągania przesuwamy gotowy rysunek (canvas.move w ciagniecie), tak jak radzi PDF.
    Po puszczeniu rysujemy cały widok, a nie tylko brakujący pasek: nowe obiekty dorysowane na końcu
    leżałyby NAD wszystkim, co już jest (np. las na budynkach), a kolejność rysowania musi być jak na mapie
    topograficznej. Z indeksem całe rysowanie i tak trwa ułamek sekundy (np. 0,1 s w skali 1:2 000)."""
    if pomiar_trwa["tak"]:
        return
    przesuniecie = abs(event.x - przeciaganie["start_x"]) + abs(event.y - przeciaganie["start_y"])
    if przesuniecie > 0:
        rysuj()
    if przesuniecie < 3:
        identyfikuj(event.x, event.y)


def skala_mapy():
    """Mianownik skali mapy (np. 10000 dla skali 1:10 000).
    Skala mówi, ile metrów w terenie przypada na 1 metr na ekranie."""
    piksele_na_metr_ekranu = canvas.winfo_fpixels("1m") * 1000   # "1m" w tkinterze to 1 milimetr
    return piksele_na_metr_ekranu / widok["skala"]


def pokaz_status(x_ekr, y_ekr):
    """Wypisuje na dole okna współrzędne punktu pod kursorem i skalę mapy."""
    x, y = ekran_na_teren(x_ekr, y_ekr)
    # jak Geoportal i QGIS: najpierw X geodezyjne (północ), potem Y (wschód)
    tekst = f"PUWG 1992:   X = {y:,.1f} m (północ)    Y = {x:,.1f} m (wschód)        skala 1:{skala_mapy():,.0f}"
    pasek.config(text=tekst.replace(",", " "))


def ruch_myszy(event):
    if not wczytywanie["trwa"]:                   # w trakcie wczytywania pasek pokazuje postęp
        pokaz_status(event.x, event.y)


def pokaz_calosc():
    """Powrót do widoku całego powiatu."""
    if zasieg is not None:
        pokaz_prostokat(zasieg)
        rysuj()


def przybliz():
    zoom(SZEROKOSC / 2, WYSOKOSC / 2, 1.5)        # zoom względem środka okna


def oddal():
    zoom(SZEROKOSC / 2, WYSOKOSC / 2, 1 / 1.5)


def zmiana_rozmiaru(event):
    """Okno zmieniło rozmiar (np. po maksymalizacji) – mapa wypełnia teraz całe okno."""
    global SZEROKOSC, WYSOKOSC
    if event.width == SZEROKOSC and event.height == WYSOKOSC:
        return
    SZEROKOSC = event.width
    WYSOKOSC = event.height
    rysuj()


# POMIAR CZASU RYSOWANIA Z INDEKSEM I BEZ (do opisu projektu i na obronę)

def ustaw_widok(srodek_x, srodek_y, mianownik):
    """Widok o środku (srodek_x, srodek_y) w terenie i skali 1:mianownik."""
    piksele_na_metr_ekranu = canvas.winfo_fpixels("1m") * 1000
    widok["skala"] = piksele_na_metr_ekranu / mianownik
    widok["x0"] = srodek_x - (SZEROKOSC / 2) / widok["skala"]
    widok["y0"] = srodek_y + (WYSOKOSC / 2) / widok["skala"]


def zmierz_widok(proby):
    """Rysuje bieżący widok z indeksem i bez niego, każdy wariant `proby` razy, i zwraca statystyki
    najszybszych prób: {True: z indeksem, False: bez indeksu}.
    - Najpierw jedno rysowanie "na rozgrzewkę", którego nie liczymy.
    - Potem warianty na zmianę: z indeksem, bez, z, bez... Gdy komputer akurat zwalnia albo przyspiesza
      (np. laptop na baterii rozpędza procesor dopiero po chwili), dotyka to obu wariantów tak samo.
    - Bierzemy najkrótszy czas, bo najmniej zakłócają go inne programy działające w tym samym czasie."""
    rysuj()                                       # rozgrzewka
    okno.update()
    najlepsze = {True: None, False: None}
    for proba in range(proby):
        for z_indeksem in (True, False):
            uzyj_indeksu.set(z_indeksem)
            rysuj()
            okno.update()                         # pokazujemy rysunek na ekranie
            if najlepsze[z_indeksem] is None or statystyka["czas_rysowania"] < najlepsze[z_indeksem]["czas_rysowania"]:
                najlepsze[z_indeksem] = dict(statystyka)
    return najlepsze


def liczba(n):
    """166908 -> "166 908" (spacja jako separator tysięcy, jak po polsku)."""
    return f"{n:,}".replace(",", " ")


def tabela_pomiaru(wiersze, proby, miejsce, srodek_x, srodek_y):
    """Tekst z wynikami pomiaru: nagłówek (dane, komputer, tryb) i tabela widok × (z indeksem, bez indeksu)."""
    if znaki_umowne.get():
        tryb = "znaki umowne GUGiK"
    else:
        tryb = "proste kolory"
    linie = [f"Pomiar czasu rysowania – {opis_danych['nazwa']}: {liczba(opis_danych['obiekty'])} obiektów, "
             f"{opis_danych['klasy']} klas",
             f"{time.strftime('%Y-%m-%d %H:%M')} | {platform.system()} {platform.release()} | "
             f"Python {platform.python_version()} | okno mapy {SZEROKOSC}×{WYSOKOSC} px | {tryb}",
             f"Indeks: {opis_danych['indeks']}. Każdy czas to najlepszy z {proby} prób "
             f"(po rozgrzewce, z indeksem i bez na zmianę).",
             f"Widoki 1:50 000 – 1:2 000 wokół punktu X = {srodek_y:.0f}, Y = {srodek_x:.0f} (PUWG 1992), {miejsce}.",
             "",
             f"{'widok':<13}{'skala':>12} | {'z indeksem':^34} | {'bez indeksu':^34} | wybór",
             f"{'':<13}{'':>12} | {'sprawdzono':>11}{'wybór [s]':>11}{'całość [s]':>12} | "
             f"{'sprawdzono':>11}{'wybór [s]':>11}{'całość [s]':>12} | szybciej"]
    for nazwa, mianownik, z, bez in wiersze:
        if z["czas_wyboru"] > 0:
            ile_razy = f"{bez['czas_wyboru'] / z['czas_wyboru']:.0f}×"
        else:
            ile_razy = "–"
        linie.append(f"{nazwa:<13}{'1:' + liczba(mianownik):>12} | "
                     f"{liczba(z['sprawdzone']):>11}{z['czas_wyboru']:>11.3f}{z['czas_rysowania']:>12.3f} | "
                     f"{liczba(bez['sprawdzone']):>11}{bez['czas_wyboru']:>11.3f}{bez['czas_rysowania']:>12.3f} | "
                     f"{ile_razy:>8}")
    linie.append("")
    linie.append("sprawdzono – ile prostokątów otaczających porównano z widokiem; wybór – czas wyboru obiektów "
                 "do narysowania; całość – czas całego rysowania (wybór + rysowanie).")
    return "\n".join(linie)


# True, gdy trwa pomiar czasu – wtedy mapa nie reaguje na myszkę i nie da się zacząć drugiego pomiaru
pomiar_trwa = {"tak": False}


def pomiar_czasu():
    """Przycisk "Pomiar czasu": te same widoki rysujemy z indeksem i bez niego (każdy kilka razy) i pokazujemy
    tabelę. Widoki: cały powiat oraz skale 1:50 000, 1:10 000 i 1:2 000 wokół środka tego, co teraz widać
    na mapie – miejsce pomiaru wybieramy więc, przesuwając mapę. Wynik dopisujemy też do pliku pomiary.txt.
    W trakcie pomiaru małe okienko "Trwa pomiar" przejmuje wszystkie kliknięcia (grab_set), żeby nie dało się
    zmienić trybu, warstw ani widoku – to zepsułoby porównanie (i nie da się zacząć drugiego pomiaru)."""
    if wczytywanie["trwa"] or len(dane) == 0 or pomiar_trwa["tak"]:
        return
    pomiar_trwa["tak"] = True
    czekaj = tk.Toplevel(okno)
    czekaj.title("Pomiar czasu")
    tk.Label(czekaj, text="Czekaj, trwa pomiar czasu. Nie ruszaj mapy!", padx=24, pady=14).pack()
    czekaj.protocol("WM_DELETE_WINDOW", lambda: None)      # tego okienka nie da się zamknąć w trakcie pomiaru
    czekaj.update()
    # okienko na środek mapy: lewy górny róg mapy na ekranie + połowa mapy − połowa okienka
    x = canvas.winfo_rootx() + canvas.winfo_width() // 2 - czekaj.winfo_width() // 2
    y = canvas.winfo_rooty() + canvas.winfo_height() // 2 - czekaj.winfo_height() // 2
    czekaj.geometry(f"+{x}+{y}")
    czekaj.update()
    try:
        czekaj.grab_set()                                    # kliknięcia w resztę programu są ignorowane
    except tk.TclError:
        pass                                                 # gdyby się nie udało – chroni nas pomiar_trwa
    try:
        tekst = wykonaj_pomiar()
    finally:
        # "finally" wykona się zawsze, nawet po błędzie – program nie zostanie zablokowany
        pomiar_trwa["tak"] = False
        czekaj.grab_release()
        czekaj.destroy()
    pokaz_wyniki_pomiaru(tekst)


def wykonaj_pomiar():
    """Właściwy pomiar (patrz pomiar_czasu). Zwraca tekst z tabelą wyników."""
    proby = 3
    stary_widok = dict(widok)
    stary_indeks = uzyj_indeksu.get()
    ekran = widoczny_prostokat()
    if ekran[0] <= zasieg[0] and ekran[1] <= zasieg[1] and ekran[2] >= zasieg[2] and ekran[3] >= zasieg[3]:
        # widać cały powiat (np. zaraz po wczytaniu) – mierzymy w miejscu, gdzie jest najwięcej obiektów
        srodek_x, srodek_y = indeks.najgestsze_miejsce(indeks_przestrzenny)
        miejsce = "najgęstsze miejsce powiatu"
    else:
        srodek_x, srodek_y = ekran_na_teren(SZEROKOSC / 2, WYSOKOSC / 2)
        miejsce = "środek bieżącego widoku"
    wiersze = []
    for nazwa, mianownik in (("cały powiat", None), ("1:50 000", 50000), ("1:10 000", 10000), ("1:2 000", 2000)):
        if mianownik is None:
            pokaz_prostokat(zasieg)
        else:
            ustaw_widok(srodek_x, srodek_y, mianownik)
        pasek.config(text=f"Pomiar czasu: {nazwa} – rysuję na zmianę z indeksem i bez…")
        wyniki = zmierz_widok(proby)
        wiersze.append((nazwa, round(skala_mapy()), wyniki[True], wyniki[False]))
    # przywracamy to, co było przed pomiarem
    widok.update(stary_widok)
    uzyj_indeksu.set(stary_indeks)
    rysuj()
    return tabela_pomiaru(wiersze, proby, miejsce, srodek_x, srodek_y)


def pokaz_wyniki_pomiaru(tekst):
    """Dopisuje wyniki do pliku pomiary.txt (obok programu) i pokazuje je w okienku."""
    print(tekst)
    plik = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pomiary.txt")
    with open(plik, "a", encoding="utf-8") as f:            # "a" – dopisujemy, kolejne pomiary się zbierają
        f.write(tekst + "\n\n")
    pasek.config(text="Pomiar zakończony – wyniki dopisane do pliku " + plik)
    # okienko z wynikami (czcionka o stałej szerokości, żeby kolumny tabeli były równe)
    okienko = tk.Toplevel(okno)
    okienko.title("Pomiar czasu – " + opis_danych["nazwa"])
    pole = tk.Text(okienko, font=("Courier New", 9), width=134, height=len(tekst.split("\n")) + 1, wrap="none")
    pole.insert("1.0", tekst)
    pole.pack(fill="both", expand=True)


# IDENTYFIKACJA OBIEKTU KLIKNIĘCIEM (wariant rozszerzony)

zaznaczenie = {"obiekt": None}      # obiekt wskazany ostatnio kliknięciem (podświetlamy go na mapie)
okno_info = {"okno": None, "tekst": None}


def trafiony(obiekt, x, y, tolerancja):
    """Czy kliknięcie w punkcie terenu (x, y) trafia w obiekt.
    punkt   – odległość od punktu nie większa niż tolerancja,
    linia   – odległość od łamanej (od najbliższego odcinka) nie większa niż tolerancja,
    poligon – punkt w wielokącie (metoda półprostej) albo blisko brzegu."""
    if obiekt["typ"] == "punkt":
        for px, py in obiekt["czesci"]:
            if math.sqrt((px - x) ** 2 + (py - y) ** 2) <= tolerancja:
                return True
        return False
    if obiekt["typ"] == "linia":
        for wsp in obiekt["czesci"]:
            if geometria.odleglosc_od_lamanej(x, y, wsp) <= tolerancja:
                return True
        return False
    for pierscienie in obiekt["czesci"]:
        if warstwy[obiekt["klasa"]]["wypelnij"] and geometria.punkt_w_wielokacie(x, y, pierscienie):
            return True
        for pierscien in pierscienie:
            if geometria.odleglosc_od_lamanej(x, y, pierscien) <= tolerancja:
                return True
    return False


def klasy_od_gory():
    """Klasy w kolejności od tej rysowanej na wierzchu do tej na samym spodzie –
    kliknięcie powinno najpierw trafić w to, co widać na górze (punkty, linie, budynki)."""
    if znaki_umowne.get() and znaki is not None:
        kolejnosc = []
        for warstwa_mapy in znaki["warstwy"]:
            if warstwa_mapy["klasa"] in dane and warstwa_mapy["klasa"] not in kolejnosc:
                kolejnosc.append(warstwa_mapy["klasa"])
    else:
        kolejnosc = list(kolejnosc_klas)
    kolejnosc.reverse()
    return kolejnosc


def identyfikuj(x_ekr, y_ekr):
    """Szuka obiektów pod kursorem i pokazuje ich klasę i atrybuty w osobnym okienku."""
    if wczytywanie["trwa"] or len(dane) == 0:
        return
    start = time.time()
    x, y = ekran_na_teren(x_ekr, y_ekr)
    tolerancja = TOLERANCJA_PIKSELI / widok["skala"]      # tolerancja w pikselach zamieniona na metry
    wokol = (x - tolerancja, y - tolerancja, x + tolerancja, y + tolerancja)
    trafienia = []
    sprawdzone = 0
    for klasa in klasy_od_gory():
        if not warstwy[klasa]["widoczna"]:
            continue                                      # niewidocznej warstwy nie da się kliknąć
        if uzyj_indeksu.get():
            kandydaci = indeks.kandydaci(indeks_przestrzenny[klasa], wokol)
        else:
            kandydaci = dane[klasa]
        sprawdzone += len(kandydaci)
        for obiekt in kandydaci:
            if prostokaty_nachodza(obiekt["prostokat"], wokol) and trafiony(obiekt, x, y, tolerancja):
                trafienia.append(obiekt)
        if len(trafienia) >= 10:
            break
    czas = time.time() - start

    canvas.delete("zaznaczenie")
    if len(trafienia) > 0:
        zaznaczenie["obiekt"] = trafienia[0]
    else:
        zaznaczenie["obiekt"] = None
    rysuj_zaznaczenie()
    pokaz_atrybuty(trafienia, x, y)
    pasek_rysowania.config(text=f"identyfikacja: znaleziono {len(trafienia)} obiektów, sprawdzono "
                                f"{sprawdzone:,} kandydatów w {czas:.3f} s".replace(",", " "))


def rysuj_zaznaczenie():
    """Podświetla wskazany obiekt grubą różową linią (rysujemy ją na wierzchu, z etykietą "zaznaczenie")."""
    obiekt = zaznaczenie["obiekt"]
    if obiekt is None:
        return
    if obiekt["typ"] == "punkt":
        for px, py in obiekt["czesci"]:
            x_ekr, y_ekr = teren_na_ekran(px, py)
            canvas.create_oval(x_ekr - 7, y_ekr - 7, x_ekr + 7, y_ekr + 7, outline=KOLOR_ZAZNACZENIA,
                               width=3, tags="zaznaczenie")
        return
    for wsp in linie_obiektu(obiekt):
        piksele = lista_pikseli(wsp)
        if len(piksele) >= 4:
            canvas.create_line(piksele, fill=KOLOR_ZAZNACZENIA, width=3, tags="zaznaczenie")


def opis_geometrii(obiekt):
    """Krótki opis geometrii: typ, liczba części i punktów."""
    punkty = 0
    if obiekt["typ"] == "punkt":
        punkty = len(obiekt["czesci"])
    else:
        for wsp in linie_obiektu(obiekt):
            punkty += len(wsp) // 2
    return f"{obiekt['typ']}, części: {len(obiekt['czesci'])}, punktów: {punkty}"


def pokaz_atrybuty(trafienia, x, y):
    """Okienko z wynikiem identyfikacji. Najpierw obiekt z wierzchu (podświetlony), pod nim te leżące niżej."""
    if okno_info["okno"] is None or not okno_info["okno"].winfo_exists():
        nowe = tk.Toplevel(okno)
        nowe.title("Identyfikacja obiektu")
        nowe.geometry("430x520")
        tekst = tk.Text(nowe, wrap="word", font=("Arial", 9))
        suwak = tk.Scrollbar(nowe, command=tekst.yview)
        tekst.configure(yscrollcommand=suwak.set)
        suwak.pack(side="right", fill="y")
        tekst.pack(side="left", fill="both", expand=True)
        tekst.tag_configure("naglowek", font=("Arial", 10, "bold"))
        okno_info["okno"] = nowe
        okno_info["tekst"] = tekst
    tekst = okno_info["tekst"]
    tekst.configure(state="normal")
    tekst.delete("1.0", "end")
    tekst.insert("end", f"Punkt: X = {y:,.1f} m, Y = {x:,.1f} m\n\n".replace(",", " "))
    if len(trafienia) == 0:
        tekst.insert("end", "Nie trafiono w żaden obiekt.")
    numer = 0
    for obiekt in trafienia:
        numer += 1
        klasa = obiekt["klasa"]
        tekst.insert("end", f"{numer}. OT_{klasa} – {gml.nazwa_klasy(klasa)}\n", "naglowek")
        tekst.insert("end", f"   geometria: {opis_geometrii(obiekt)}\n")
        for nazwa in obiekt["atrybuty"]:
            tekst.insert("end", f"   {nazwa}: {obiekt['atrybuty'][nazwa]}\n")
        tekst.insert("end", "\n")
    tekst.configure(state="disabled")              # tylko do czytania
    okno_info["okno"].lift()


# --- PANEL WARSTW (wariant rozszerzony) ---

zmienne_warstw = {}         # klasa -> BooleanVar: czy warstwa jest widoczna
zmienne_kategorii = {}      # kategoria -> BooleanVar: włącza/wyłącza wszystkie klasy kategorii
zmienne_grubosci = {}       # klasa -> IntVar: grubość linii
przyciski_kolorow = {}      # klasa -> przycisk pokazujący kolor warstwy
napisy_warstw = {}          # klasa -> pole wyboru z nazwą klasy (szare, gdy klasa nie jest rysowana w tej skali)
kolory_napisow = {}         # klasa -> obecny kolor napisu (żeby nie zmieniać go bez potrzeby)


def oznacz_warstwy_w_skali(rysowane):
    """Szary napis w panelu = tej klasy przy obecnej skali nie rysujemy, bo jej styl ma zakres skal
    (np. budowle od 1:25 001 znikają). rysowane = zbiór klas rysowanych teraz albo None (wszystkie)."""
    for klasa in napisy_warstw:
        if rysowane is None or klasa in rysowane:
            kolor = "black"
        else:
            kolor = "#a0a0a0"
        if kolory_napisow.get(klasa) != kolor:
            napisy_warstw[klasa].config(fg=kolor)
            kolory_napisow[klasa] = kolor


def zmien_widocznosc(klasa):
    warstwy[klasa]["widoczna"] = zmienne_warstw[klasa].get()
    rysuj()


def zmien_kategorie(kategoria):
    """Włącza albo wyłącza wszystkie klasy jednej kategorii naraz."""
    widoczna = zmienne_kategorii[kategoria].get()
    for klasa in warstwy:
        if klasa[:2] == kategoria:
            warstwy[klasa]["widoczna"] = widoczna
            zmienne_warstw[klasa].set(widoczna)
    rysuj()


def zmien_kolor(klasa):
    """Okno wyboru koloru; askcolor zwraca ((r, g, b), "#rrggbb") albo (None, None), gdy anulujemy."""
    wynik = colorchooser.askcolor(color=warstwy[klasa]["kolor"], parent=okno, title="Kolor warstwy " + klasa)
    if wynik[1] is None:
        return
    kolor = wynik[1]
    warstwy[klasa]["kolor"] = kolor
    if warstwy[klasa]["wypelnij"] or klasa.endswith("_P"):
        warstwy[klasa]["obrys"] = ciemniejszy(kolor)
    else:
        warstwy[klasa]["obrys"] = kolor
    przyciski_kolorow[klasa].config(bg=kolor)
    rysuj()


def zmien_grubosc(klasa):
    try:
        grubosc = zmienne_grubosci[klasa].get()
    except tk.TclError:          # w polu jest coś, co nie jest liczbą
        return
    warstwy[klasa]["grubosc"] = max(1, min(grubosc, 10))
    rysuj()


def zbuduj_panel_warstw():
    """Lista warstw po lewej: klasy pogrupowane według kategorii (SW, SK, BU, PT…).
    W każdym wierszu: kolor (kliknięcie otwiera wybór koloru), grubość linii i włącz/wyłącz.
    Kolor i grubość działają w prostych kolorach; przy znakach umownych wygląd bierzemy ze stylów."""
    for element in lista_warstw.winfo_children():          # usuwamy listę poprzedniego powiatu
        element.destroy()
    zmienne_warstw.clear()
    zmienne_kategorii.clear()
    zmienne_grubosci.clear()
    przyciski_kolorow.clear()
    napisy_warstw.clear()
    kolory_napisow.clear()
    # "lambda k=klasa: ..." zapamiętuje, której klasy dotyczy dany przycisk
    # (bez k=klasa wszystkie przyciski wskazywałyby ostatnią klasę z pętli)
    for kategoria in gml.KATEGORIE:
        klasy = []
        for klasa in sorted(dane):
            if klasa[:2] == kategoria:
                klasy.append(klasa)
        if len(klasy) == 0:
            continue
        zmienne_kategorii[kategoria] = tk.BooleanVar(value=True)
        tk.Checkbutton(lista_warstw, text=f"{kategoria} – {gml.KATEGORIE[kategoria]}", font=("Arial", 9, "bold"),
                       variable=zmienne_kategorii[kategoria],
                       command=lambda k=kategoria: zmien_kategorie(k)).pack(anchor="w", pady=(6, 0))
        for klasa in klasy:
            wiersz = tk.Frame(lista_warstw)
            wiersz.pack(fill="x", padx=(18, 0))
            # kwadracik z kolorem warstwy; kliknięcie (<Button-1>) otwiera okno wyboru koloru
            przycisk = tk.Label(wiersz, width=2, bg=warstwy[klasa]["kolor"], relief="solid", bd=1, cursor="hand2")
            przycisk.bind("<Button-1>", lambda event, k=klasa: zmien_kolor(k))
            przycisk.pack(side="left")
            przyciski_kolorow[klasa] = przycisk
            zmienne_grubosci[klasa] = tk.IntVar(value=warstwy[klasa]["grubosc"])
            pole = tk.Spinbox(wiersz, from_=1, to=10, width=3, textvariable=zmienne_grubosci[klasa],
                              command=lambda k=klasa: zmien_grubosc(k))
            pole.bind("<Return>", lambda event, k=klasa: zmien_grubosc(k))
            pole.pack(side="left", padx=3)
            zmienne_warstw[klasa] = tk.BooleanVar(value=warstwy[klasa]["widoczna"])
            opis = f"{klasa} {gml.nazwa_klasy(klasa)} ({len(dane[klasa]):,})".replace(",", " ")
            napis = tk.Checkbutton(wiersz, text=opis, font=("Arial", 8), variable=zmienne_warstw[klasa],
                                   command=lambda k=klasa: zmien_widocznosc(k))
            napis.pack(side="left")
            napisy_warstw[klasa] = napis
    panel_canvas.yview_moveto(0)


def odswiez_przewijanie(event):
    """Lista zmieniła rozmiar – ustawiamy, jak daleko da się ją przewinąć."""
    panel_canvas.configure(scrollregion=panel_canvas.bbox("all"))


# --- WCZYTYWANIE DANYCH (folder albo ZIP) ---

dane = {}               # klasa (np. "BUBD_A") -> lista obiektów
warstwy = {}            # klasa -> ustawienia warstwy (kolor, widoczność...)
kolejnosc_klas = []     # kolejność rysowania prostymi kolorami
zasieg = None           # prostokąt całego powiatu
indeks_przestrzenny = {}            # klasa -> siatka (indeks.py)
wczytywanie = {"trwa": False}
statystyka = {"sprawdzone": 0, "czas_wyboru": 0.0, "narysowane": 0, "czas_rysowania": 0.0}   # przy każdym rysowaniu
opis_danych = {"nazwa": "", "obiekty": 0, "klasy": 0, "indeks": ""}   # do nagłówka pomiaru czasu


def pokaz_postep(tekst):
    """Napis o postępie wczytywania w pasku na dole. okno.update() odświeża okno w trakcie długiej pracy."""
    pasek.config(text=tekst)
    okno.update()


def otworz_dane(sciezka):
    """Wczytuje powiat z folderu albo pliku ZIP i pokazuje go w całości."""
    global dane, warstwy, kolejnosc_klas, zasieg, indeks_przestrzenny
    wczytywanie["trwa"] = True
    canvas.delete("all")
    nowe_dane, opis = gml.wczytaj_dane(sciezka, pokaz_postep)
    if len(nowe_dane) == 0:
        wczytywanie["trwa"] = False
        pasek.config(text="Nie znaleziono plików BDOT10k (OT_xxxx_A/L/P.xml) w: " + sciezka)
        return
    # indeks budujemy raz, zaraz po wczytaniu – potem przy każdym rysowaniu tylko z niego korzystamy
    pokaz_postep("Buduję indeks przestrzenny...")
    start = time.time()
    nowy_zasieg = gml.zasieg_danych(nowe_dane)
    indeks_przestrzenny = indeks.zbuduj_indeks(nowe_dane, nowy_zasieg)
    opis = opis + f", indeks zbudowany w {time.time() - start:.1f} s"
    print(indeks.opis_indeksu(indeks_przestrzenny))
    wczytywanie["trwa"] = False
    dane = nowe_dane
    warstwy = {}
    for klasa in dane:
        warstwy[klasa] = ustawienia_domyslne(klasa)
    kolejnosc_klas = sorted(dane, key=miejsce_w_kolejnosci)
    zasieg = nowy_zasieg
    zaznaczenie["obiekt"] = None
    teksty_napisow.clear()                        # treści napisów liczymy od nowa dla nowych obiektów
    zbuduj_panel_warstw()
    okno.title("BDOT10k – " + os.path.basename(sciezka.rstrip("/\\")))
    opis_danych["nazwa"] = os.path.basename(sciezka.rstrip("/\\"))
    opis_danych["obiekty"] = sum(len(lista) for lista in dane.values())
    opis_danych["klasy"] = len(dane)
    opis_danych["indeks"] = indeks.opis_indeksu(indeks_przestrzenny)
    print(opis)
    pokaz_calosc()                                # pierwszy widok: cały powiat
    pasek.config(text=opis)


def otworz_folder():
    if wczytywanie["trwa"]:
        return
    sciezka = filedialog.askdirectory(parent=okno, title="Wybierz folder z paczką BDOT10k powiatu",
                                      initialdir=FOLDER_DANYCH)
    if sciezka:
        otworz_dane(sciezka)


def otworz_zip():
    if wczytywanie["trwa"]:
        return
    sciezka = filedialog.askopenfilename(parent=okno, title="Wybierz plik ZIP z paczką BDOT10k powiatu",
                                         initialdir=FOLDER_DANYCH, filetypes=[("Paczka BDOT10k", "*.zip")])
    if sciezka:
        otworz_dane(sciezka)


# --- PROGRAM ---

# znaki umowne z pliku znaki.json (jeśli go nie ma – trzeba raz uruchomić qml_na_json.py)
znaki = wczytaj_plik_znakow()
if znaki is None:
    print("Brak pliku znaki/znaki.json – uruchom qml_na_json.py; na razie działają tylko proste kolory")
else:
    print(f"Znaki umowne: {len(znaki['warstwy'])} warstw i {len(znaki.get('napisy', []))} rodzajów napisów "
          f"z pliku znaki.json")
napisy_wedlug_priorytetu = przygotuj_napisy()

# okienko: u góry przyciski, w środku mapa, na dole pasek ze współrzędnymi i czasem rysowania
okno = tk.Tk()
okno.title("BDOT10k – przeglądarka")

przyciski = tk.Frame(okno)
przyciski.pack(fill="x")
tk.Button(przyciski, text="Otwórz folder…", command=otworz_folder).pack(side="left", padx=2, pady=2)
tk.Button(przyciski, text="Otwórz ZIP…", command=otworz_zip).pack(side="left", padx=2, pady=2)
tk.Button(przyciski, text="Pokaż całość", command=pokaz_calosc).pack(side="left", padx=(12, 2), pady=2)
tk.Button(przyciski, text="Przybliż +", command=przybliz).pack(side="left", padx=2, pady=2)
tk.Button(przyciski, text="Oddal −", command=oddal).pack(side="left", padx=2, pady=2)
znaki_umowne = tk.BooleanVar(value=False)
przelacznik_znakow = tk.Checkbutton(przyciski, text="Znaki umowne GUGiK", variable=znaki_umowne, command=rysuj)
przelacznik_znakow.pack(side="left", padx=12)
pokaz_napisy = tk.BooleanVar(value=True)
przelacznik_napisow = tk.Checkbutton(przyciski, text="Napisy", variable=pokaz_napisy, command=rysuj)
przelacznik_napisow.pack(side="left", padx=(0, 12))
if znaki is None:
    przelacznik_znakow.config(state="disabled")       # bez znaki.json nie ma czego włączać
    przelacznik_napisow.config(state="disabled")
uzyj_indeksu = tk.BooleanVar(value=True)
tk.Checkbutton(przyciski, text="Indeks przestrzenny", variable=uzyj_indeksu,
               command=rysuj).pack(side="left")
tk.Button(przyciski, text="Pomiar czasu", command=pomiar_czasu).pack(side="left", padx=12, pady=2)

# pasek na dole pakujemy przed mapą, żeby zawsze był widoczny, nawet w małym oknie;
# ma dwa wiersze: współrzędne i skala, a pod nimi statystyka rysowania
dol = tk.Frame(okno)
dol.pack(side="bottom", fill="x")
pasek = tk.Label(dol, text="Wybierz folder z danymi powiatu", anchor="w")
pasek.pack(side="top", fill="x")
pasek_rysowania = tk.Label(dol, text="", anchor="w", fg="#444444")
pasek_rysowania.pack(side="top", fill="x")

# środek okna: po lewej panel warstw, po prawej mapa
srodek = tk.Frame(okno)
srodek.pack(fill="both", expand=True)

# panel warstw: przewijana lista (Canvas z ramką w środku + pasek przewijania)
panel = tk.Frame(srodek)
panel.pack(side="left", fill="y")
tk.Label(panel, text="Warstwy", font=("Arial", 10, "bold")).pack(anchor="w", padx=4)
panel_canvas = tk.Canvas(panel, width=360, highlightthickness=0)
przewijanie = tk.Scrollbar(panel, orient="vertical", command=panel_canvas.yview)
panel_canvas.configure(yscrollcommand=przewijanie.set)
przewijanie.pack(side="right", fill="y")
panel_canvas.pack(side="left", fill="both", expand=True)
lista_warstw = tk.Frame(panel_canvas)
panel_canvas.create_window((0, 0), window=lista_warstw, anchor="nw")
lista_warstw.bind("<Configure>", odswiez_przewijanie)

canvas = tk.Canvas(srodek, width=SZEROKOSC, height=WYSOKOSC, bg="white", highlightthickness=0)
canvas.pack(side="left", fill="both", expand=True)

# podpinamy funkcje pod zdarzenia myszy i zmianę rozmiaru okna;
# kółko podpinamy do całego okna (bind_all), a kolko_myszy sprawdza, czy jesteśmy nad mapą czy nad panelem
okno.bind_all("<MouseWheel>", kolko_myszy)        # kółko na Windowsie
okno.bind_all("<Button-4>", kolko_myszy)          # kółko na Linuksie (do góry)
okno.bind_all("<Button-5>", kolko_myszy)          # kółko na Linuksie (w dół)
canvas.bind("<ButtonPress-1>", wcisniecie)
canvas.bind("<B1-Motion>", ciagniecie)
canvas.bind("<ButtonRelease-1>", puszczenie)
canvas.bind("<Motion>", ruch_myszy)
canvas.bind("<Configure>", zmiana_rozmiaru)

# na start: folder podany przy uruchomieniu (python mapa.py <folder>) albo okno wyboru folderu
if len(sys.argv) > 1:
    okno.after(100, otworz_dane, sys.argv[1])
else:
    okno.after(100, otworz_folder)

# na Windowsie okienko lubi otworzyć się pod VS Code – na chwilę stawiamy je na wierzchu
okno.attributes("-topmost", True)
okno.after(1000, okno.attributes, "-topmost", False)

okno.mainloop()
