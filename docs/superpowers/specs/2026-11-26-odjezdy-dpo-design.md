# Odjezdy MHD Ostrava pod počasím: návrh

Datum: 2026-11-26
Stav: čeká na schválení
Navazuje na: [2026-11-26-ranni-pocasi-design.md](2026-11-26-ranni-pocasi-design.md)

## Záměr

Uživatel má starý projekt `ES-D-P-O-`: ESP32 tabuli s odjezdy tramvají Dopravního podniku Ostrava ze zastávky Třebovická, s přepínáním směru Poruba / Centrum tlačítkem. Chce stejnou funkci na ranní stránce pod počasím, oba směry najednou, a zastávky si sám doplňovat v nastavení. K tomu animovanou tramvaj, která se blíží k zastávce podle toho, za kolik minut jede nejbližší spoj.

## Cíle

- Sekce „Odjezdy“ pod počasím, pro každou nastavenou zastávku její směry, každý směr s nejbližšími spoji.
- Zastávky a směry nastavitelné v nastavení bez úpravy kódu.
- Sekce se sama obnovuje, i když stránka zůstane otevřená.
- Výpadek DPO nesmí rozbít stránku ani počasí.
- Animace tramvaje pro každý směr podle minut do nejbližšího spoje.

## Mimo rozsah

- Vyhledávání zastávek podle názvu (kód si uživatel dohledá na dashboard.dpo.cz).
- Úprava nebo běh ESP32 projektu. Složka `ES-D-P-O-` zůstává beze změny, slouží jen jako zdroj logiky.
- Notifikace, plánování cesty, jiní dopravci než DPO.

## Čeho se vyvarovat

- Odjezdy, které jsou vidět, ale jsou staré (bez informace, kdy byly načtené).
- Pomalé načtení ranní stránky kvůli DPO.
- Animace, která ruší nebo běží bez důvodu.
- Použití cizích fotek nebo loga DPO.

## Zdroj dat (ověřeno 2026-11-26)

Neoficiální vnitřní API webu dashboard.dpo.cz, stejné jako v ESP32 projektu:

- `POST https://dashboard.dpo.cz/api/server`, hlavičky `Content-Type: application/json`, `Origin: https://dashboard.dpo.cz`, `Referer: https://dashboard.dpo.cz/apps/departures`.
- Tělo: `{"endpoint": "navi/group/stoptimes?numberOfDepartures=30&groupID=<KÓD>&startTime=<unix s>&lineID=", "apiMethod": "GET", "data": {}}`.
- Odpověď: `status` (`"ok"`), `data.stop.name` (např. „Třebovická“), `data.stop.trips[]` s poli `shortName` (linka), `headsign` (cíl, např. „Poruba,vozovna“ bez mezery za čárkou), `platform` (řetězec „1“, „2“, …), `mode` (`TRAM`, `BUS`), `scheduledDeparture` a `realtimeDeparture` (unix sekundy; ESP kód počítal i s milisekundami, takže hodnoty nad 10^12 dělit 1000), `departureDelay` (nespolehlivé, často `null`, nepoužívat).
- Na Třebovické: nástupiště 1 tramvaje směr Poruba, 2 směr Centrum, 3 a 4 autobus 39.
- API může kdykoli přestat fungovat nebo se změnit.

## Zvažované přístupy

1. **Server skládá HTML sekce odjezdů, stránka si ji každých 30 s stáhne jako hotový kus HTML (`GET /odjezdy`) a vymění.** Odjezdy jsou vidět hned při prvním načtení, málo JavaScriptu, stejný princip jako zbytek aplikace. **Vybráno.**
2. Server vrací JSON, prohlížeč skládá řádky v JavaScriptu. Víc kódu, dvojí vykreslování.
3. Prohlížeč volá DPO napřímo. Nepůjde kvůli CORS a vystavilo by vnitřní API.

Rozložení na mobilu: **varianta A, směry pod sebou** (celý cíl spoje). Zamítnutá varianta B: směry vedle sebe bez cíle. Na počítači (od 1024 px) jsou směry jedné zastávky vedle sebe.

Vizuální předloha: [2026-11-26-odjezdy-dpo-mockup.html](2026-11-26-odjezdy-dpo-mockup.html) (varianta A a nastavení; animace tramvaje v předloze není).

## Co bylo rozhodnuto

### Hlavní stránka

- Sekce „Odjezdy“ pod počasím (pod detaily, přes celou šířku). Vpravo od nadpisu „aktualizováno HH:MM“.
- Pro každou zastávku: název zastávky z API (dokud není znám, kód), pod ním bloky směrů v pořadí z nastavení.
- Blok směru: název směru, koleje s tramvají (viz Animace), pak nejvýš **5** nejbližších spojů.
- Řádek spoje: štítek linky (neutrální, bez barev linek), cíl (za čárku doplnit mezeru: „Poruba, vozovna“), vpravo „X min“ a pod tím skutečný čas odjezdu HH:MM. Pokud je spoj zpožděný aspoň o 1 minutu (skutečný minus plánovaný odjezd, zaokrouhleno), za časem „+N“ ve varovné barvě.
- Spoje s méně než 1 minutou do odjezdu se nezobrazují (jako na tabuli).
- Směr bez spojů: „Teď nic nejede.“
- Zastávka, pro kterou API selže: „Odjezdy teď nejdou načíst.“ (ostatní zastávky i počasí se ukazují normálně).
- Když nejsou nastavené žádné zastávky, sekce se vůbec nezobrazí.
- Časy ve 24h formátu, v zóně Europe/Prague.

### Obnova

- Stránka každých 30 s stáhne `GET /odjezdy` (HTML sekce) a nahradí ji.
- Když je karta skrytá (telefon zamčený), obnova se pozastaví. Po návratu se odjezdy obnoví hned. Pokud byla stránka skrytá déle než 15 minut, načte se znovu celá (aby bylo čerstvé i počasí, typicky ráno po včerejším otevření).
- Mezi obnovami JavaScript každou minutu sám odpočítává „X min“ a posouvá tramvaj (řádky nesou čas odjezdu jako data atribut). Spoj, který se dostane pod 1 minutu, zmizí.
- Když obnova z prohlížeče selže (telefon offline, server nedostupný), zůstane poslední sekce, odpočet dál běží a od druhého neúspěchu za sebou se vedle nadpisu místo „aktualizováno HH:MM“ ukáže „neaktuální, naposledy HH:MM“ ve varovné barvě. Po úspěšné obnově zmizí.
- „aktualizováno HH:MM“ je čas, kdy server sekci složil. Selhání jednotlivé zastávky ukazuje její vlastní hláška.
- Na serveru krátká cache odpovědi DPO v paměti, 20 s na zastávku, aby víc zařízení nebo rychlé obnovy nezatěžovaly DPO. Na disk se odjezdy neukládají.
- Při prvním načtení stránky server odjezdy stáhne rovnou (krátký timeout 4 s, ať se kvůli DPO nezdrží počasí).

### Animace tramvaje

- Vlastní zjednodušená SVG tramvaj podle fotky Stadler Tramlink DPO: světle modrá skříň, bílé dveře, bílý pruh dole, tmavé čelo. Bez loga a bez cizích obrázků.
- Každý směr má pod názvem úzký pás s kolejemi a značkou zastávky vpravo.
- Poloha tramvaje odpovídá minutám do nejbližšího zobrazeného spoje: 0 min u zastávky, 15 min a víc na začátku pásu, mezi tím lineárně.
- Při načtení přijede tramvaj zleva na svou pozici, při obnově se plynule posune (CSS transition na `transform`).
- Směr bez spojů nebo chyba API: tramvaj stojí šedá na začátku pásu.
- Při `prefers-reduced-motion` bez pohybu, tramvaj jen stojí na pozici.

### Nastavení

- Nová část „Odjezdy“ pod stávajícími poli, před tlačítkem Uložit (jedno uložení pro vše).
- Karta pro každou zastávku: pole „Kód zastávky“ (např. Z50146), pokud je znám název, ukáže se v hlavičce karty, ikona koše odebere zastávku.
- Směry zastávky: řádky „nástupiště“ (jedno nebo víc čísel oddělených čárkou) a „název směru“, křížek odebere řádek. „Přidat směr“ přidá řádek. Nápověda: „Vlevo číslo nástupiště (víc čísel odděl čárkou), vpravo název směru.“
- „Přidat zastávku“ přidá prázdnou kartu s jedním prázdným směrem.
- Validace: kód zastávky písmena a číslice (např. `Z50146`), nástupiště čísla nebo písmena oddělená čárkou, název směru neprázdný. Chyby pod příslušným polem. Zcela prázdné řádky a karty se při uložení zahodí.
- Výchozí stav: žádné zastávky.
- Ukládá se do stejného `settings.json`. Starý soubor bez zastávek se načte jako „žádné zastávky“.

## Rozhodnutí na straně návrhu (uživatel je neviděl jako otázky)

- 5 spojů na směr, škála animace 15 minut.
- Minuty do odjezdu se zaokrouhlují dolů (0:59 je „0 min“ a skryje se, 1:59 je „1 min“). Na tabuli se zaokrouhlovalo, tady je bezpečnější spoj neukazovat déle, než se dá stihnout.
- Odjezdy patří k ranní stránce: město v nastavení zůstává povinné a sekce se zobrazuje pod počasím, i ve stavu „Nemám předpověď.“.
- Při obnově se JS odpočet a selhání obnovy řeší podle části Obnova.
- Zastávky se stahují souběžně, timeout 4 s platí pro všechny dohromady.
- Obnova po 30 s, cache 20 s, timeout 4 s, plné načtení po 15 min ve skrytém stavu.
- Zpoždění se počítá z rozdílu časů, ne z `departureDelay`.
- Linky bez barev (drží se jedna akcentní barva stránky). Typ vozidla se nerozlišuje.
- Bez zastávek se sekce skryje.
- Název zastávky se bere z API při stahování odjezdů a ukládá se k zastávce do nastavení jen pro zobrazení v nastavení (nebo se drží v paměti; volba na staviteli).

## Nechává se na staviteli

- Struktura modulů, názvy polí formuláře pro seznam zastávek, způsob přidávání a odebírání karet v JS.
- Přesná kresba SVG tramvaje a kolejí, délky animací.
- Testy: parsování odpovědi DPO (vzorek uložený jako testovací data), filtr nástupišť, minuty, zpoždění, sekundy i milisekundy, chyby API, validace nastavení, routa `/odjezdy`.
