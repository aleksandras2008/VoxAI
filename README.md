# VoxAI

*Hold a key to dictate into any window, and hear AI assistants' replies read aloud. Windows only. Interface in Lithuanian; speech in Lithuanian, English and Russian.*

Diktavimas balsu ir dirbtinio intelekto atsakymų skaitymas garsu „Windows“ kompiuteryje.

- **Diktavimas.** Laikai mygtuką, kalbi, atleidi: tekstas įrašomas į aktyvų langą. Balsas atpažįstamas tavo kompiuteryje.
- **Skaitymas balsu.** Perskaito „Claude Code“, „Cline“, „Antigravity“, „CodeGPT“ ir „Hermes“ atsakymus.
- **Kalbos:** lietuvių, anglų, rusų.

## Įdiegimas

1. Spausk **Code**, tada **Download ZIP**, ir išskleisk į nuolatinę vietą, pavyzdžiui, `C:\VoxAI`.
2. Paleisk `idiegti.bat`.

Diegiklis pats parsiunčia, ko trūksta:

| Kas | Dydis |
|---|---|
| Python 3.11, jei jo nėra (per `winget`) | apie 25 MB |
| Bibliotekos | keli šimtai MB; su NVIDIA plokšte daugiau nei 1 GB |
| Kalbos atpažinimo modelis Whisper `large-v3-turbo` | apie 1,6 GB |
| Du lietuviški balsai, veikiantys be interneto | apie 130 MB |

Jei siuntimas nutrūksta, paleisk `idiegti.bat` dar kartą.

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
- „VS Code“, „Chrome“ ir „Edge“ languose po padiktuoto teksto automatiškai paspaudžiamas Enter, todėl žinutė iškart išsiunčiama.
- Numatytieji balsai yra „Microsoft“ (`edge-tts`): skaitomas tekstas siunčiamas į jų serverius. Jei to nenori, nustatymuose pasirink lietuvišką balsą su prierašu „be interneto“.
- Padiktuotas tekstas įrašomas į `diktavimas.log` programos aplanke. Failas lieka tavo kompiuteryje.
- Kad skaitymo mygtukas „VS Code“ atpažintų atidarytą pokalbį, įjunk nustatymą `editor.accessibilitySupport`: `on`.
- Jei klaviatūroje Print Screen siunčia Insert, programos aplanke sukurk tuščią failą `insert.on`: tada Insert darys ekrano nuotrauką.

## Balsų licencijos

Balsai parsiunčiami iš [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main/lt/lt_LT) ir turi savo sąlygas:

- **Reginutė:** CC-BY-4.0, Vilniaus universiteto LIEPA garsynas.
- **Ingutė** (Robertas & Claude): NewGenLTU Open RAIL-D 1.0. Viešindamas šiuo balsu sukurtą garsą, nurodyk, kad jis sukurtas kompiuteriu.
