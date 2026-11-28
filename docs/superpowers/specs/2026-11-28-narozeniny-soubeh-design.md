# Současné úpravy narozenin: návrh

Datum: 2026-11-28
Stav: schváleno
Navazuje na: [2026-11-28-narozeniny-design.md](2026-11-28-narozeniny-design.md)

## Záměr

Dva lidé mohou mít `/narozeniny` otevřené současně a oba uložit. Dnes formulář ukládá celý seznam, takže pozdější uložení tiše přepíše dřívější: přidaný člověk zmizí, smazaný se vrátí. Po změně se uloží jen to, co daný člověk opravdu změnil. Varování se ukáže jen tehdy, když dva lidé změní téhož člověka každý jinak.

## Cíle a hranice

- Souběžné přidání, úprava a smazání různých lidí se sloučí bez ztráty.
- Střet u stejného člověka nic tiše nepřepíše. Uživatel ho uvidí a rozhodne.
- Načtení, sloučení a zápis souboru proběhnou jako celek i při víc procesech.
- Mimo rozsah: Nastavení (rozhodnutí uživatele), živé zobrazení změn ostatních, historie verzí.
- Čeho se vyvarovat: ztráty dat při jakémkoli pořadí uložení. Ruční úprava `birthdays.json` nesmí rozbít stránku.

## Zvažované přístupy

1. **Formulář si nese původní seznam ve skrytém poli a server porovná tři verze.** Server si nic nepamatuje a formulář zůstává. **Vybráno uživatelem.**
2. Server drží historii verzí a formulář posílá jen číslo verze. Přibude soubor s historií a jeho promazávání. U stránky bez přihlášení se nic nezíská.
3. Každá změna řádku se ukládá hned přes JavaScript. Stránku by bylo nutné přepsat a bez JS by nefungovala.

## Návrh

### ID u každého člověka

- `Birthday` dostane pole `id: str` s `compare=False`. Rovnost se tak dál počítá jen z obsahu a stávající testy platí.
- `birthdays.json` ukládá `"id"` u každého záznamu.
- Záznam bez ID, s neplatným nebo zdvojeným ID (starý nebo ručně upravený soubor) dostane při načtení ID odvozené z obsahu a pořadí. Hash `name|day|month|year|index` se zkrátí na 8 hex znaků. Dvě stránky otevřené nad stejným souborem tak dostanou stejná ID. Po prvním uložení jsou ID trvalá.
- Nový člověk dostane náhodné ID (`secrets.token_hex(4)`), které se nepotká s žádným existujícím.

### Formulář

- Každý řádek má skryté `bday-{k}-id` (u nového řádku prázdné).
- Formulář má skryté pole `base`. Je v něm JSON seznamu tak, jak byl při zobrazení stránky (id, jméno, den, měsíc, rok).
- Při chybě ve formuláři se `base` posílá dál beze změny. Slučuje se tak pořád vůči tomu, co člověk původně viděl.

### Sloučení při uložení

Tři verze: **původní** (`base`), **moje** (odeslaný formulář) a **aktuální** (soubor teď). Pro každé ID platí:

| původní | moje | aktuální | výsledek |
|---|---|---|---|
| není | je | není | přidat (já přidal) |
| není | není | je | nechat (přidal někdo jiný) |
| je | je | je | beze změny u mě: aktuální; beze změny u druhého: moje; obojí stejně: cokoli; **jinak střet** |
| je | není | je | aktuální = původní: smazat; **jinak střet** (já smazal, druhý upravil) |
| je | není | není | smazané oběma, nic |
| je | je | není | moje = původní: zůstane smazané; **jinak střet** (já upravil, druhý smazal) |

- Když oba ve stejnou chvíli přidají úplně stejného člověka (stejné jméno a datum), nový záznam se nepřidá podruhé.
- ID v odeslaném formuláři, které v původním seznamu nebylo (podvržené nebo zastaralé), se bere jako nový člověk.
- Chybí-li `base` nebo je poškozené (stránka otevřená před nasazením), uloží se celý seznam jako dosud.

### Střet

- Neuloží se nic. Stránka se vrátí s kódem 409. Nahoře je hláška „Mezitím seznam upravil někdo jiný. Zkontroluj označené řádky a ulož znovu.“
- Řádky ukazují aktuální seznam se všemi mými změnami bez střetu. U každého střetu je označený řádek:
  - oba upravili: řádek s **mou** verzí a poznámkou „Mezitím ho někdo změnil na: Jana, 2. 12.“;
  - já upravil, druhý smazal: řádek s mou verzí, bez ID, s poznámkou „Mezitím ho někdo smazal. Uložením ho vrátíš.“;
  - já smazal, druhý upravil: řádek s **jeho** verzí a poznámkou „Mezitím ho někdo upravil. Jestli ho chceš smazat, odeber ho.“
- `base` je teď aktuální soubor. Další uložení tedy potvrdí, co uživatel na stránce vidí.

### Zámek

Načtení, sloučení a zápis proběhnou pod `fcntl.flock` na souboru `birthdays.json.lock` vedle dat. Zámek drží i mezi procesy, kdyby se někdy spustilo víc workerů. Dočasný soubor pro zápis dostane jedinečné jméno.

## Rozhodnutí, která jsem udělal sám (k ověření)

- Při střetu se neuloží nic, ani části bez střetu. Uživatel všechno zkontroluje a uloží jedním klikem.
- Stejného člověka přidaného dvakrát najednou zapíšu jen jednou.
- Zastaralá stránka bez `base` uloží celý seznam jako dosud. Nastane to jen jednou, po nasazení.
- Zámek přes `fcntl` funguje jen na Linuxu. Server i vývoj běží na Linuxu.

## Odhad práce

Malá až střední změna ve 3 souborech (`birthdays.py`, `main.py`, `birthdays.html`), plus testy na každý řádek tabulky výše. Zhruba 3 úkoly: ID a migrace, sloučení se zámkem, střet ve formuláři.
