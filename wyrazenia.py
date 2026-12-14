# wyrazenia.py – nasz mały interpreter wyrażeń QGIS (treść napisów i filtry ze stylów wtyczki GUGiK)
# Projekt z Geometrii obliczeniowej, dr hab. inż. Waldemar Izdebski
#
# W stylach wtyczki treść napisu nie jest zwykłym polem, tylko wyrażeniem QGIS, np.
#     CASE WHEN regexp_match("ulicaCecha", 'most') THEN ''
#          WHEN length(concat("ulicaNazwa2", "ulicaNazwa1")) * 9 < length($geometry)
#          THEN trim(concat("ulicaNazwa2", ' ', "ulicaNazwa1")) END
# Żeby odczytać reguły ze stylów (wymaganie z PDF), a nie przepisywać ich ręcznie, wyrażenie:
#   1. dzielimy na tokeny (liczby, napisy, nazwy pól, operatory) – funkcja tokeny,
#   2. zamieniamy na drzewo (parser zstępujący, "recursive descent") – funkcja parsuj,
#   3. drzewo zapisujemy w znaki.json (to zwykłe słowniki i listy, więc JSON je przyjmie),
#   4. w programie mapy liczymy wartość drzewa dla konkretnego obiektu – funkcja oblicz.
# Postać drzewa w JSON:
#   "tekst", 12.5, null      – stała (napis, liczba, brak wartości)
#   {"pole": "nazwa"}        – atrybut obiektu
#   {"zmienna": "$length"}   – długość obiektu ($geometry – sam obiekt, np. do length($geometry))
#   {"f": "upper", "arg": [...]} – funkcja albo działanie ("=", "+", "and", "case", "in"...)
# Brak wartości (NULL) działa jak w QGIS: porównanie z NULL daje NULL, a if/CASE traktują NULL jak fałsz.

import math
import re

SLOWA_KLUCZOWE = {"AND", "OR", "NOT", "IN", "IS", "NULL", "CASE", "WHEN", "THEN", "ELSE", "END",
                  "TRUE", "FALSE", "LIKE", "ILIKE"}

WZOR_TOKENU = re.compile(r"""
    (?P<spacja>\s+)
  | (?P<liczba>\d+\.\d*|\.\d+|\d+)
  | (?P<napis>'(?:[^'\\]|\\.|'')*')
  | (?P<pole>"(?:[^"]|"")*")
  | (?P<zmienna>\$[A-Za-z_]+)
  | (?P<nazwa>[A-Za-z_ąćęłńóśźżĄĆĘŁŃÓŚŹŻ][A-Za-z0-9_ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]*)
  | (?P<operator><>|!=|<=|>=|\|\||[=<>+\-*/%(),\[\]])
""", re.VERBOSE)


class BladWyrazenia(Exception):
    """Wyrażenie, którego nie umiemy odczytać (np. nieznana funkcja)."""


def tokeny(tekst):
    """"upper( NAZWA )" -> [("nazwa", "upper"), ("op", "("), ("nazwa", "NAZWA"), ("op", ")")]."""
    wynik = []
    i = 0
    while i < len(tekst):
        m = WZOR_TOKENU.match(tekst, i)
        if m is None:
            raise BladWyrazenia(f"nieznany znak {tekst[i]!r} w wyrażeniu")
        i = m.end()
        rodzaj = m.lastgroup
        t = m.group()
        if rodzaj == "spacja":
            continue
        if rodzaj == "liczba":
            wynik.append(("liczba", float(t)))
        elif rodzaj == "napis":
            # '' w środku to apostrof, a \n to nowa linia (np. 'pl.\n' – nazwa placu w dwóch wierszach)
            srodek = t[1:-1].replace("''", "'").replace("\\n", "\n").replace("\\'", "'")
            wynik.append(("napis", srodek))
        elif rodzaj == "pole":
            wynik.append(("pole", t[1:-1].replace('""', '"')))
        elif rodzaj == "zmienna":
            wynik.append(("zmienna", t.lower()))
        elif rodzaj == "nazwa" and t.upper() in SLOWA_KLUCZOWE:
            wynik.append(("slowo", t.upper()))
        elif rodzaj == "nazwa":
            wynik.append(("nazwa", t))
        else:
            wynik.append(("op", t))
    return wynik


class Parser:
    """Parser zstępujący: każdy poziom pierwszeństwa działań to osobna metoda, od najsłabszego (OR)
    do najsilniejszego (liczba, pole, nawias). Dzięki temu a OR b AND c = 1 + 2 * 3 daje dobre drzewo."""

    def __init__(self, lista, tlumacz_pole):
        self.t = lista
        self.i = 0
        self.tlumacz_pole = tlumacz_pole    # nazwa pola ze stylu (np. NAZWA) -> atrybut w GML (nazwa)

    def podglad(self):
        if self.i < len(self.t):
            return self.t[self.i]
        return ("koniec", None)

    def bierz(self):
        token = self.podglad()
        self.i += 1
        return token

    def czy(self, rodzaj, wartosc=None):
        token = self.podglad()
        return token[0] == rodzaj and (wartosc is None or token[1] == wartosc)

    def oczekuj(self, rodzaj, wartosc=None):
        if not self.czy(rodzaj, wartosc):
            raise BladWyrazenia(f"oczekiwano {wartosc or rodzaj}, jest {self.podglad()[1]!r}")
        return self.bierz()

    def wyrazenie(self):
        return self.lub()

    def lub(self):
        lewa = self.i_()
        while self.czy("slowo", "OR"):
            self.bierz()
            lewa = {"f": "or", "arg": [lewa, self.i_()]}
        return lewa

    def i_(self):
        lewa = self.nie()
        while self.czy("slowo", "AND"):
            self.bierz()
            lewa = {"f": "and", "arg": [lewa, self.nie()]}
        return lewa

    def nie(self):
        if self.czy("slowo", "NOT"):
            self.bierz()
            return {"f": "not", "arg": [self.nie()]}
        return self.porownanie()

    def porownanie(self):
        lewa = self.sklejanie()
        if self.czy("op") and self.podglad()[1] in ("=", "<>", "!=", "<", ">", "<=", ">="):
            op = self.bierz()[1]
            if op == "<>":
                op = "!="
            return {"f": op, "arg": [lewa, self.sklejanie()]}
        negacja = False
        if self.czy("slowo", "NOT"):              # x NOT IN (...)
            self.bierz()
            negacja = True
        if self.czy("slowo", "IN"):
            self.bierz()
            self.oczekuj("op", "(")
            lista = [self.wyrazenie()]
            while self.czy("op", ","):
                self.bierz()
                lista.append(self.wyrazenie())
            self.oczekuj("op", ")")
            wynik = {"f": "in", "arg": [lewa] + lista}
            return {"f": "not", "arg": [wynik]} if negacja else wynik
        if self.czy("slowo", "IS"):               # x IS NULL, x IS NOT NULL
            self.bierz()
            nie = False
            if self.czy("slowo", "NOT"):
                self.bierz()
                nie = True
            self.oczekuj("slowo", "NULL")
            return {"f": "is not null" if nie else "is null", "arg": [lewa]}
        if negacja:
            raise BladWyrazenia("NOT w złym miejscu")
        return lewa

    def sklejanie(self):
        lewa = self.suma()
        while self.czy("op", "||"):
            self.bierz()
            lewa = {"f": "||", "arg": [lewa, self.suma()]}
        return lewa

    def suma(self):
        lewa = self.iloczyn()
        while self.czy("op") and self.podglad()[1] in ("+", "-"):
            op = self.bierz()[1]
            lewa = {"f": op, "arg": [lewa, self.iloczyn()]}
        return lewa

    def iloczyn(self):
        lewa = self.jednoargumentowe()
        while self.czy("op") and self.podglad()[1] in ("*", "/", "%"):
            op = self.bierz()[1]
            lewa = {"f": op, "arg": [lewa, self.jednoargumentowe()]}
        return lewa

    def jednoargumentowe(self):
        if self.czy("op", "-"):
            self.bierz()
            return {"f": "*", "arg": [-1.0, self.jednoargumentowe()]}
        return self.podstawowe()

    def podstawowe(self):
        rodzaj, wartosc = self.bierz()
        if rodzaj in ("liczba", "napis"):
            return wartosc
        if rodzaj == "pole":
            return {"pole": self.tlumacz_pole(wartosc)}
        if rodzaj == "zmienna":
            return {"zmienna": wartosc}
        if rodzaj == "slowo" and wartosc == "NULL":
            return None
        if rodzaj == "slowo" and wartosc in ("TRUE", "FALSE"):
            return wartosc == "TRUE"
        if rodzaj == "slowo" and wartosc == "CASE":
            return self.case()
        if rodzaj == "op" and wartosc == "(":
            w = self.wyrazenie()
            self.oczekuj("op", ")")
            return w
        if rodzaj == "nazwa":
            if self.czy("op", "("):              # wywołanie funkcji, np. upper( NAZWA )
                self.bierz()
                argumenty = []
                if not self.czy("op", ")"):
                    argumenty.append(self.wyrazenie())
                    while self.czy("op", ","):
                        self.bierz()
                        argumenty.append(self.wyrazenie())
                self.oczekuj("op", ")")
                nazwa = wartosc.lower()
                if nazwa not in FUNKCJE:
                    raise BladWyrazenia(f"nieznana funkcja {wartosc}")
                return {"f": nazwa, "arg": argumenty}
            return {"pole": self.tlumacz_pole(wartosc)}     # pole bez cudzysłowu, np. NAZWA
        raise BladWyrazenia(f"nieoczekiwane {wartosc!r}")

    def case(self):
        """CASE WHEN warunek THEN wartość [WHEN ...] [ELSE wartość] END -> {"f": "case", "arg": [w1, v1, ..., inaczej]}."""
        argumenty = []
        while self.czy("slowo", "WHEN"):
            self.bierz()
            argumenty.append(self.wyrazenie())
            self.oczekuj("slowo", "THEN")
            argumenty.append(self.wyrazenie())
        inaczej = None
        if self.czy("slowo", "ELSE"):
            self.bierz()
            inaczej = self.wyrazenie()
        self.oczekuj("slowo", "END")
        argumenty.append(inaczej)
        return {"f": "case", "arg": argumenty}


def parsuj(tekst, tlumacz_pole=lambda nazwa: nazwa):
    """Tekst wyrażenia QGIS -> drzewo (słowniki i listy, gotowe do zapisania w JSON)."""
    p = Parser(tokeny(tekst), tlumacz_pole)
    drzewo = p.wyrazenie()
    if p.i != len(p.t):
        raise BladWyrazenia(f"nadmiarowe {p.podglad()[1]!r} na końcu wyrażenia")
    return drzewo


# --- LICZENIE WARTOŚCI DRZEWA DLA OBIEKTU ---

def jako_liczba(x):
    """Atrybuty w GML są napisami ("12.5"); do porównań z liczbą zamieniamy je na liczbę. None, jeśli się nie da."""
    if isinstance(x, bool):
        return 1.0 if x else 0.0
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return None


def jako_tekst(x):
    """Wartość -> napis do wyświetlenia: 12.0 -> "12", 12.5 -> "12.5", None -> None."""
    if x is None:
        return None
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float):
        if x == int(x):
            return str(int(x))
        return str(x)
    if isinstance(x, tuple):                       # geometria
        return ""
    return str(x)


def prawda(x):
    """Wartość logiczna jak w QGIS: NULL, 0 i pusty napis to fałsz."""
    if x is None:
        return False
    if isinstance(x, str):
        return x != ""
    return bool(x)


def porownaj(a, b):
    """-1, 0 albo 1; liczbowo, gdy obie strony da się zamienić na liczby, inaczej jak napisy. None przy NULL."""
    if a is None or b is None:
        return None
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        la = jako_liczba(a)
        lb = jako_liczba(b)
        if la is not None and lb is not None:
            return (la > lb) - (la < lb)
    sa = jako_tekst(a)
    sb = jako_tekst(b)
    return (sa > sb) - (sa < sb)


def dlugosc_obiektu(obiekt):
    """$length: długość linii w metrach – suma długości odcinków wszystkich części (Pitagoras)."""
    if obiekt is None or obiekt["typ"] != "linia":
        return 0.0
    if "dlugosc" in obiekt:                        # długość podana z zewnątrz (patrz tresc_napisu w mapa.py)
        return obiekt["dlugosc"]
    suma = 0.0
    for wsp in obiekt["czesci"]:
        for i in range(0, len(wsp) - 2, 2):
            suma += math.hypot(wsp[i + 2] - wsp[i], wsp[i + 3] - wsp[i + 1])
    return suma


def zawin_slowa(tekst, dlugosc):
    """wordwrap(napis, n): łamie napis na wiersze po słowach tak, żeby wiersz miał najwyżej n znaków
    (słowo dłuższe niż n zostaje w całości)."""
    wiersze = []
    biezacy = ""
    for slowo in tekst.split():
        if biezacy == "":
            biezacy = slowo
        elif len(biezacy) + 1 + len(slowo) <= dlugosc:
            biezacy = biezacy + " " + slowo
        else:
            wiersze.append(biezacy)
            biezacy = slowo
    if biezacy != "":
        wiersze.append(biezacy)
    return "\n".join(wiersze)


def f_length(a):
    if isinstance(a, tuple) and a[0] == "geometria":      # length($geometry)
        return dlugosc_obiektu(a[1])
    if a is None:
        return None
    return float(len(jako_tekst(a)))


def f_round(a, miejsca=0.0):
    a = jako_liczba(a)
    if a is None:
        return None
    return round(a, int(miejsca or 0))


def f_regexp_match(napis, wzor):
    if napis is None or wzor is None:
        return None
    return re.search(wzor, jako_tekst(napis)) is not None


def f_wordwrap(napis, dlugosc, *reszta):
    if napis is None:
        return None
    return zawin_slowa(jako_tekst(napis), abs(int(jako_liczba(dlugosc) or 0)) or 1)


# funkcje QGIS, które umiemy liczyć (wszystkie, które występują w stylach napisów wtyczki, i kilka podobnych)
FUNKCJE = {
    "upper": lambda a: None if a is None else jako_tekst(a).upper(),
    "lower": lambda a: None if a is None else jako_tekst(a).lower(),
    "trim": lambda a: None if a is None else jako_tekst(a).strip(),
    "concat": lambda *a: "".join(jako_tekst(x) for x in a if x is not None),
    "length": f_length,
    "round": f_round,
    "regexp_match": f_regexp_match,
    "wordwrap": f_wordwrap,
    "coalesce": lambda *a: next((x for x in a if x is not None), None),
    "to_string": lambda a: jako_tekst(a),
    "to_real": lambda a: jako_liczba(a),
    "to_int": lambda a: None if jako_liczba(a) is None else float(int(jako_liczba(a))),
    "if": None,          # liczone osobno (leniwie – tylko wybrana gałąź), patrz oblicz
}


def oblicz(w, obiekt):
    """Wartość drzewa wyrażenia dla obiektu (słownik z gml.py: atrybuty i geometria)."""
    if not isinstance(w, dict):
        return w                                   # stała: napis, liczba, None, True/False
    if "pole" in w:
        return obiekt["atrybuty"].get(w["pole"])
    if "zmienna" in w:
        if w["zmienna"] == "$length":
            return dlugosc_obiektu(obiekt)
        if w["zmienna"] == "$geometry":
            return ("geometria", obiekt)
        return None
    f = w["f"]
    arg = w["arg"]
    if f == "if":                                  # if(warunek, gdy_prawda, gdy_fałsz)
        if prawda(oblicz(arg[0], obiekt)):
            return oblicz(arg[1], obiekt)
        return oblicz(arg[2], obiekt) if len(arg) > 2 else None
    if f == "case":                                # pary (warunek, wartość), na końcu ELSE
        for k in range(0, len(arg) - 1, 2):
            if prawda(oblicz(arg[k], obiekt)):
                return oblicz(arg[k + 1], obiekt)
        return oblicz(arg[-1], obiekt)
    if f == "and":                                 # logika trójwartościowa jak w SQL: fałsz > NULL > prawda
        a = oblicz(arg[0], obiekt)
        if a is not None and not prawda(a):
            return False
        b = oblicz(arg[1], obiekt)
        if b is not None and not prawda(b):
            return False
        if a is None or b is None:
            return None
        return True
    if f == "or":
        a = oblicz(arg[0], obiekt)
        if prawda(a):
            return True
        b = oblicz(arg[1], obiekt)
        if prawda(b):
            return True
        if a is None or b is None:
            return None
        return False
    wartosci = [oblicz(x, obiekt) for x in arg]
    if f == "not":
        return None if wartosci[0] is None else not prawda(wartosci[0])
    if f == "is null":
        return wartosci[0] is None or wartosci[0] == ""
    if f == "is not null":
        return not (wartosci[0] is None or wartosci[0] == "")
    if f in ("=", "!=", "<", ">", "<=", ">="):
        wynik = porownaj(wartosci[0], wartosci[1])
        if wynik is None:
            return None
        return {"=": wynik == 0, "!=": wynik != 0, "<": wynik < 0, ">": wynik > 0,
                "<=": wynik <= 0, ">=": wynik >= 0}[f]
    if f == "in":
        if wartosci[0] is None:
            return None
        return any(porownaj(wartosci[0], x) == 0 for x in wartosci[1:])
    if f == "||":
        if wartosci[0] is None or wartosci[1] is None:
            return None
        return jako_tekst(wartosci[0]) + jako_tekst(wartosci[1])
    if f in ("+", "-", "*", "/", "%"):
        a, b = wartosci
        if a is None or b is None:
            return None
        if f == "+" and isinstance(a, str) and isinstance(b, str):
            return a + b                           # w QGIS + skleja dwa napisy, np. 'rondo ' + nazwa
        la = jako_liczba(a)
        lb = jako_liczba(b)
        if la is None or lb is None:
            return None
        if f == "+":
            return la + lb
        if f == "-":
            return la - lb
        if f == "*":
            return la * lb
        if lb == 0:
            return None
        return la / lb if f == "/" else la % lb
    return FUNKCJE[f](*wartosci)


def tekst_napisu(w, obiekt, miejsca_po_przecinku=None):
    """Treść napisu dla obiektu: napis albo None (pusty napis = brak napisu, jak w QGIS).
    miejsca_po_przecinku – gdy styl każe formatować liczby (np. wysokość "103.5")."""
    wartosc = oblicz(w, obiekt)
    if miejsca_po_przecinku is not None:
        liczba = jako_liczba(wartosc)
        if liczba is not None and not isinstance(wartosc, bool):
            return f"{liczba:.{miejsca_po_przecinku}f}"
    tekst = jako_tekst(wartosc)
    if tekst is None or tekst.strip() == "":
        return None
    if re.fullmatch(r"-?\d+\.\d+", tekst):
        # liczba zapisana w GML jako napis, np. wysokość poziomicy "30.00" – QGIS pokazuje ją jako liczbę: "30"
        return jako_tekst(float(tekst))
    return tekst


# test: python wyrazenia.py
if __name__ == "__main__":
    obiekt = {"typ": "linia", "czesci": [[0.0, 0.0, 300.0, 400.0]],
              "atrybuty": {"ulicaCecha": "ul.", "ulicaNazwa1": "Boczna", "szerokosc": "25", "nazwa": "Wisła",
                           "statusEksploatacji": "żeglowny", "kodKarto10k": "0010_606"}}
    przyklady = [
        """CASE WHEN regexp_match( "ulicaCecha" ,'most') THEN ''
           WHEN length(concat( "ulicaNazwa2" , "ulicaNazwa1" ))*9<length($geometry)
           THEN trim(concat( "ulicaNazwa2" ,' ', "ulicaNazwa1" )) END""",
        "if(szerokosc>20, if (STATUSEKS = 'żeglowny', upper( \"NAZWA\" ),\"NAZWA\" ),'')",
        "\"KOD10K\" IN ('0010_606', '0010_610') and wysokosc is null",
        "'pl.\\n' + \"ulicaNazwa1\"",
        "round(1234 / 1000, 1)",
        "wordwrap('Zespół Szkół Ogólnokształcących nr 1', 15)",
    ]
    pola = {"KOD10K": "kodKarto10k", "STATUSEKS": "statusEksploatacji"}
    for tekst in przyklady:
        drzewo = parsuj(tekst, lambda n: pola.get(n, n.lower() if n.isupper() else n))
        print(repr(oblicz(drzewo, obiekt)))
