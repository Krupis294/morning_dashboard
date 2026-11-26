# Ranní počasí

Osobní ranní stránka: předpověď na celý den a jasná odpověď, jestli si vzít deštník. Hlídá déšť a sníh od chvíle, kdy stránku otevřeš, do nastaveného času (třeba návratu z práce). Data jsou z [Open-Meteo](https://open-meteo.com/) a nepotřebují API klíč.

Návrh: [docs/superpowers/specs/2026-11-26-ranni-pocasi-design.md](docs/superpowers/specs/2026-11-26-ranni-pocasi-design.md)

## Lokální vývoj

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -c constraints.txt
.venv/bin/pytest
POCASI_DATA_DIR=./data .venv/bin/uvicorn app.main:create_default_app --factory --reload --port 8000
```

Stránka běží na <http://localhost:8000>. Nastavení a poslední stažená předpověď se ukládají do `./data`.

Verze knihoven jsou připnuté v `constraints.txt`, aby kontejner dostal stejné verze, jaké prošly testy. Po povýšení knihoven ve vývojovém prostředí soubor obnov příkazem `.venv/bin/pip freeze > constraints.txt`.

## Založení kontejneru v Proxmoxu (jednou)

1. V Proxmoxu: úložiště `local` → **CT Templates** → **Templates** → stáhnout `debian-13-standard`.
2. **Create CT**:
   - Hostname třeba `pocasi`, ponechat **Unprivileged container** zapnuté.
   - Heslo roota a do **SSH public key** vložit veřejný klíč ze svého počítače (`~/.ssh/id_ed25519.pub`).
   - Šablona `debian-13-standard`, disk 4 GB, 1 jádro, 512 MB RAM.
   - Síť: DHCP. V routeru si pro kontejner rezervuj pevnou adresu, ať se nemění.
3. Kontejner spustit a ověřit, že se na něj dostaneš: `ssh root@<adresa>`.

## Nasazení a aktualizace

Z kořene repozitáře na svém počítači:

```bash
./deploy/deploy.sh root@<adresa-kontejneru>
```

Skript nahraje aplikaci do `/opt/ranni-pocasi`, při prvním spuštění doinstaluje Python a vytvoří službu `ranni-pocasi`, a pak ji restartuje. Stejný příkaz slouží i pro každou další aktualizaci.

Stránka pak běží na `http://<adresa-kontejneru>:8000`. Na mobilu si ji můžeš přidat na plochu.

## Provoz

- Data (nastavení a poslední předpověď): `/var/lib/ranni-pocasi`
- Logy: `journalctl -u ranni-pocasi -f`
- Restart: `systemctl restart ranni-pocasi`
- Stránka je bez přihlášení, takže ji nevystavuj mimo domácí síť.
