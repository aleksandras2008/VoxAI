# VoxAI

[English](README.md) · **Lietuvių**

*Laikyk mygtuką ir diktuok į bet kurį langą, o dirbtinio intelekto atsakymus išgirsk balsu. Tik „Windows“. Kalba – apie 100 kalbų.*

- **Diktavimas.** Laikai mygtuką, kalbi, atleidi: tekstas įrašomas į aktyvų langą. Balsas atpažįstamas tavo kompiuteryje (Whisper), su NVIDIA plokšte – vaizdo plokštėje.
- **Skaitymas balsu.** Perskaito „Claude Code“, „Cline“, „Antigravity“, „CodeGPT“ ir „Hermes“ atsakymus.
- **Kalbos.** Nustatymuose rinkiesi bet kurią iš ~100 „Whisper“ kalbų. Balsai: „Microsoft“ (internetu) daugumai kalbų, be to, diegiant pasirinktoms kalboms parsiunčiami balsai be interneto („Piper“). Nustatymų langas rodomas ta kalba, kurią pasirinkai (lietuvių, anglų, rusų, vokiečių, lenkų, latvių, ispanų, prancūzų; kitoms – anglų).

## Įdiegimas

1. Spausk **Code**, tada **Download ZIP**, ir išskleisk į nuolatinę vietą, pavyzdžiui, `C:\VoxAI`.
2. Paleisk `install.bat`. Kai paklaus, įrašyk savo kalbų kodus, pavyzdžiui, `lt en de`, arba spausk Enter (`lt en ru`). Diegimo tekstai angliški.

Diegiklis pats parsiunčia, ko trūksta:

| Kas | Dydis |
|---|---|
| Python 3.11, jei jo nėra (per `winget`) | apie 25 MB |
| Bibliotekos | keli šimtai MB; su NVIDIA plokšte daugiau nei 1 GB |
| Kalbos atpažinimo modelis „Whisper“ `large-v3-turbo` (vienas visoms kalboms) | apie 1,6 GB |
| Pasirinktų kalbų balsai be interneto, iki dviejų kalbai, jei tokių yra | apie 60 MB vienam balsui |

Jei siuntimas nutrūksta, paleisk `install.bat` dar kartą. Kitas kalbas pridėsi paleisdamas jį iš naujo.

NVIDIA vaizdo plokštė nebūtina, bet be jos atpažinimas lėtesnis.

## Mygtukai

| Mygtukas | Ką daro |
|---|---|
| PgDn (laikyti) | Diktuoti |
| PgUp | Skaityti atsakymą, pristabdyti, tęsti |
| F9 | Laisvos rankos: klausosi be mygtuko |

Mygtukus, kalbą, balsą ir greitį keisk per nuorodą **VoxAI** darbalaukyje.

## Ką verta žinoti

- Mygtukai veikia tik tada, kai atidarytas „Claude“ arba „VS Code“ langas.
- „VS Code“, „Chrome“ ir „Edge“ languose po padiktuoto teksto automatiškai paspaudžiamas Enter, todėl žinutė iškart išsiunčiama. Nustatymuose („Po diktavimo spausti Enter“) tai galima išjungti, ir tekstas tik įrašomas.
- Numatytieji balsai yra „Microsoft“ (`edge-tts`): skaitomas tekstas siunčiamas į jų serverius. Jei to nenori, nustatymuose pasirink balsą su prierašu „be interneto“; jis yra tik toms kalboms, kurios turi „Piper“ balsą.
- Padiktuotas tekstas įrašomas į `dictation.log` programos aplanke. Failas lieka tavo kompiuteryje.
- Kad skaitymo mygtukas „VS Code“ atpažintų atidarytą pokalbį, įjunk nustatymą `editor.accessibilitySupport`: `on`.
- Jei klaviatūroje Print Screen siunčia Insert, programos aplanke sukurk tuščią failą `insert.on`: tada Insert darys ekrano nuotrauką.

## Balsų licencijos

Balsai parsiunčiami iš [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) ir turi savo sąlygas (žr. kiekvieno balso modelio kortelę). Du lietuviški:

- **Reginutė:** CC-BY-4.0, Vilniaus universiteto LIEPA garsynas.
- **Ingutė** (Robertas & Claude): NewGenLTU Open RAIL-D 1.0. Viešindamas šiuo balsu sukurtą garsą, nurodyk, kad jis sukurtas kompiuteriu.
