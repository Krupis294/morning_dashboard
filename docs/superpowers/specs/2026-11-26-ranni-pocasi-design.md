# Ranní počasí: návrh

Datum: 2026-11-26
Stav: čeká na schválení

## Záměr

Osobní webová stránka, kterou si jeden člověk otevře každé ráno před odchodem do práce, hlavně na mobilu a občas na počítači. Ukáže počasí na celý den a hlavně jasně řekne, jestli si má vzít deštník. To podle toho, jestli od teď do nastaveného času (obvykle návrat z práce) hrozí déšť nebo sníh.

Je to základ, na který se budou postupně přidávat další funkce. Ty budou taky v Pythonu, proto je celá aplikace v Pythonu.

Stránka poběží lokálně na Proxmoxu (verze 9.2.2) v novém LXC kontejneru a bude dostupná jen v domácí síti.

## Cíle

- Verdikt k deštníku je vidět okamžitě po otevření stránky na mobilu, bez scrollování.
- Předpověď na celý den: aktuální teplota a stav, max/min, pocitová teplota, vítr, východ a západ slunce, hodinový přehled.
- Stránka nastavení: město, čas „Hlídat do“, hranice pravděpodobnosti srážek, hranice množství srážek.
- Responzivní web: mobil je hlavní, na počítači se obsah rozloží do šířky.
- Světlý i tmavý režim podle systému.
- Nasazení do Debian LXC jako systemd služba, aktualizace jedním skriptem z vývojového počítače.

## Mimo rozsah (teď)

- Push notifikace na mobil (ntfy, Telegram). Může přijít později jako „další věc“.
- Přihlášení, více uživatelů, více měst najednou.
- Docker, OCI image.
- Historie počasí, statistiky.

## Čeho se vyvarovat (i kdyby to technicky fungovalo, byl by to neúspěch)

- Ráno pomalé načítání nebo prázdná stránka, která se teprve dotahuje.
- Nejasný verdikt: uživatel musí z čísel sám odvozovat, jestli deštník brát.
- Na mobilu je potřeba scrollovat, aby byl vidět verdikt.
- Když zdroj dat zrovna nejde, stránka je prázdná nebo spadne.
- Závislost na API klíči nebo registraci.

## Omezení

- Zdroj dat: Open-Meteo (zdarma pro nekomerční použití, bez API klíče). Forecast API a Geocoding API.
- Python. Cílový systém Debian 13 (Python 3.13). Vývoj probíhá na Arch Linuxu.
- Uživatelské rozhraní česky.
- Jen domácí síť, bez autentizace.

## Zvažované přístupy

### Technologie aplikace

1. **Python + FastAPI, stránky skládá server (Jinja2), minimum JavaScriptu.** Rychlé načtení na mobilu, žádný build krok, v kontejneru stačí Python. **Vybráno.** Důvod: jednoduché, rychlé, a další plánované funkce jsou v Pythonu.
2. Go, celá aplikace jako jeden binární soubor. Nejjednodušší nasazení, ale Go je pro budoucí úpravy méně vhodné než Python, ve kterém budou další funkce.
3. Node + React. Zbytečně těžké pro jednu ranní stránku (build, mnoho závislostí).

### Nasazení na Proxmox

1. **Čisté Debian LXC, aplikace jako systemd služba.** Nejlehčí, žádná vrstva navíc. **Vybráno.** Na Proxmoxu zatím Docker neběží a kontejner bude stejně nový.
2. Docker v LXC nebo VM, docker-compose. Vrstva navíc, když Docker zatím nikde není.
3. OCI image spuštěný přímo jako LXC (Proxmox 9.1+). Každá aktualizace by znamenala znovu založit kontejner, a aktualizací bude hodně.

## Co bylo rozhodnuto

### Hlavní obrazovka (varianta A, „Verdikt jako titulek“)

Vizuální předloha: [2026-11-26-ranni-pocasi-mockup.html](2026-11-26-ranni-pocasi-mockup.html) (fragment pro náhledový nástroj; některé barvy rámu jako `--text-secondary` patří nástroji, ne aplikaci). Obsahuje rozložení na počítači, všechny stavy verdiktu a stránku nastavení. Kde se předloha a tento dokument liší (chybový stav), platí dokument.

Pořadí shora (mobil, jeden sloupec):

1. Hlavička: název města, datum česky („čtvrtek 26. listopadu“), ikona ozubeného kolečka vpravo, vede do nastavení.
2. Verdikt: ikona, velký nadpis, jedna věta s detaily (viz Stavy verdiktu).
3. Teď: aktuální teplota velkým písmem, popis stavu („Zataženo“), max a min dne, ikona stavu.
4. Po hodinách: vodorovně posuvný pás dlaždic (hodina, ikona, teplota, % srážek). Hodiny v hlídaném okně se srážkami nad hranicí jsou zvýrazněné akcentní barvou. Poslední hodina okna má akcentní obrys. Hodiny po konci okna jsou ztlumené. Nad pásem popisek „Po hodinách“ a vpravo „do 17:00“.
5. Detaily 2×2: vítr (km/h), pocitová teplota, východ slunce, západ slunce.

Na počítači (od cca 1024 px): nahoře dvousloupcově, verdikt vlevo (širší), teplota a detaily vpravo. Pod tím přes celou šířku hodinový pás, který se vejde celý bez posouvání.

### Stavy verdiktu (texty jsou schválené)

| Stav | Ikona | Nadpis | Věta |
|---|---|---|---|
| Déšť | deštník (akcent) | Vezmi si deštník. | Od **14:00** prší, nejvíc **75 %** v 15:00. Hlídám do 17:00. |
| Sníh | vločka (akcent) | Vezmi si deštník. | Od **9:00** sněží, nejvíc **60 %** v 11:00. Hlídám do 17:00. |
| Nic nehrozí | slunce/stav (šedá) | Deštník nech doma. | Do 17:00 nejvýš **15 %** šance na srážky. |
| Po nastaveném čase | jako výše | podle zítřka | nad verdiktem štítek „Zítra, pátek 27. 11.“, věta začíná „Zítra do 17:00…“ |
| Žádná použitelná data | mrak přeškrtnutý (varovná barva) | Nemám předpověď. | Open-Meteo teď neodpovídá. Zkus stránku obnovit za chvíli. |

Čísla ve větách jsou příklady, doplňují se z dat.

**Když se předpověď nepodaří stáhnout:**

- Pokud existuje uložená předpověď, která pokrývá hlídané okno, verdikt se normálně spočítá z ní. Pod větu verdiktu se přidá nenápadná poznámka „Předpověď z 5:30, novější se nepodařilo stáhnout.“ Poznámka se ukazuje jen tehdy, když poslední stažení selhalo a uložená data jsou starší než 1 hodina. Čerstvá cache po jednom nepovedeném stažení nic neruší.
- Stav „Nemám předpověď.“ nahrazuje verdikt jen tehdy, když uložená data chybí nebo nepokrývají hlídané okno (třeba jsou ze včerejška).
- Žádné automatické opakování na stránce. Další pokus o stažení proběhne při dalším otevření nebo obnovení stránky.

**Večerní režim (zobrazuje se zítřek):**

- Na zítřek se přepne verdikt, hodinový pás (od 6:00), max a min dne (s popiskem „zítra“) a východ a západ slunce.
- Na „teď“ zůstane aktuální teplota, popis stavu, pocitová teplota a vítr, protože jsou to aktuální hodnoty.
- Datum v hlavičce zůstává dnešní, zítřek ohlašuje štítek nad verdiktem.

### Logika deštníku

- **Okno:** od aktuální hodiny do času „Hlídat do“ ve stejný den.
- **Po nastaveném čase** (aktuální čas je po „Hlídat do“): vyhodnocuje se zítřek, okno od 6:00 do „Hlídat do“. Začátek v 6:00 je rozhodnutí návrhu, ne uživatele, a dá se později udělat nastavitelným.
- **Pravidlo:** deštník doporučit, pokud v kterékoli hodině okna platí `pravděpodobnost srážek >= hranice %` NEBO `srážky (mm) >= hranice mm`.
- **Výchozí hranice:** 50 % a 0,3 mm za hodinu. Obě se dají změnit v nastavení.
- **Déšť vs. sníh:** podle WMO kódu počasí (a/nebo `snowfall`) v hodinách, které pravidlo spustily. Pokud je tam sníh i déšť, věta zmíní obojí.
- **Údaje ve větě:** začátek = první hodina, která pravidlo splnila; „nejvíc X % v HH:00“ = maximum pravděpodobnosti v okně a hodina, kdy nastane. U klidného stavu se uvádí maximum pravděpodobnosti v okně.
- Časy se počítají v časové zóně vybraného místa (Open-Meteo `timezone=auto`, geocoding vrací zónu místa).

### Nastavení

Mobilní stránka, otevírá se přes ozubené kolečko, šipka zpět vede na hlavní stránku. Popisky nad poli, nápověda pod poli.

- **Město:** pole s vyhledáváním podle názvu, pod ním seznam výsledků (název + kraj a stát). Uloží se název, kraj, stát, zeměpisná šířka a délka a časová zóna. Bez výběru ze seznamu nelze uložit.
- **Hlídat do:** výběr hodiny (0–23) a minuty (po 5 minutách), vždy ve 24h formátu bez ohledu na jazyk zařízení. Nápověda „Obvykle čas, kdy jdeš z práce domů.“ Výchozí 17:00.
- **Deštník od šance na srážky:** posuvník 0–100 %, krok 5. Výchozí 50 %.
- **Deštník od množství srážek:** číslo v mm za hodinu, krok 0,1. Výchozí 0,3. Nápověda „Stačí jedna hodina nad kteroukoli z obou hranic.“
- Tlačítko **Uložit**.

Nastavení se ukládá na serveru (platí pro všechna zařízení).

### Vzhled

- Jediný akcent je modrá (`#2b56cc` ve světlém, `#7393ff` v tmavém režimu). Znamená „něco si vezmi“. Klidné stavy jsou šedé. Varovná barva jen pro chybový stav.
- Neutrální chladné šedé pozadí, žádné fialové gradienty.
- Písmo Geist, číslice tabulárně. Ikony Phosphor. Obojí hostované lokálně u aplikace (stránka nesmí záviset na CDN).
- Zaoblení: bloky 16–20 px, dlaždice a pole 12 px, štítky 8 px.
- Světlý/tmavý režim podle `prefers-color-scheme`. Tokeny barev jsou v předloze.
- Žádné pomlčky typu `—` v textech.

### Provoz a nasazení

- Debian 13 LXC na Proxmoxu 9.2.2, aplikace pod neprivilegovaným uživatelem jako systemd služba.
- Skript pro první instalaci v kontejneru (balíčky, uživatel, virtualenv, systemd jednotka).
- Skript pro aktualizaci spouštěný z vývojového počítače: nahraje kód přes SSH (rsync), doinstaluje závislosti, restartuje službu.
- Návod (README) na založení kontejneru v Proxmoxu.
- Bez autentizace, jen domácí síť.

## Rozhodnutí na straně návrhu (uživatel je neviděl jako otázky)

- Zítřejší okno začíná v 6:00.
- Server si pamatuje poslední úspěšně staženou předpověď (na disku), aby ji ukázal, když Open-Meteo neodpovídá.
- Když ještě není nastavené město (první spuštění), hlavní stránka ukáže prázdný stav s odkazem do nastavení místo verdiktu.
- Při výpadku dat se verdikt počítá z uložené předpovědi, pokud pokrývá okno (viz „Když se předpověď nepodaří stáhnout“).
- Ve večerním režimu se přepínají jen údaje o dni, aktuální hodnoty zůstávají (viz „Večerní režim“).
- Aplikace bydlí v kořeni `/home/kuba/web_dashboard`. Složka `ES-D-P-O-` (samostatný git repozitář s odjezdovou tabulí DPO pro ESP32) se nemění, nepatří do gitu aplikace a nenahrává se při nasazení. S touto aplikací teď nesouvisí.

## Nechává se na staviteli

- Struktura modulů a souborů, volba správy závislostí.
- Formát uložení nastavení a cache (JSON soubor stačí).
- Jak dlouho držet předpověď v cache před dalším stažením (rozumně 10–30 minut) a zda stahovat při otevření stránky, nebo na pozadí.
- Přesné mapování WMO kódů na české popisy a ikony.
- Port služby, parametry kontejneru (CPU, RAM, disk) v návodu.
- Testovací strategie. Logika verdiktu musí být pokrytá testy (déšť, sníh, nic, po čase, hranice, chybějící data).
- Hodinový pás: od aktuální hodiny do konce dne, u zítřka od 6:00.
