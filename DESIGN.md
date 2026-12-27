# Designguide for Gavmild

Denne guiden sier hvordan sidene skal se ut. Den bygger på variablene i `app/static/css/main.css`. Der koden ikke følger guiden ennå, står det under [Avvik i dag](#avvik-i-dag).

## Det viktigste

1. **Knapper er røde eller grå.** Rød er handlingen vi venter at brukeren tar. Grå er alt annet.
2. **Blått er ikke en knappefarge.** Blått betyr lenke, fokus eller informasjon.
3. **Høyst én rød knapp per skjema, kort eller modal.**
4. **Bruk variablene.** Ikke skriv fargekoder rett i regler, maler eller JavaScript.

## Farger

| Rolle | Variabel | Brukes til |
|---|---|---|
| Merkefarge | `--color-primary` | Hovedknapper, bunnlinja på mobil, valgt filter |
| Lenke og fokus | `--color-accent` | Lenker, brødsmuler, fokusramme |
| Suksess | `--color-success-*` | Meldinger, «Aktivert», tatte ønsker |
| Feil og sletting | `--color-error-*` | Feilmeldinger, sletteknapper |
| Info | `--color-info-*` | Infomeldinger, listemerker |
| Advarsel | `--color-warning-*` | Merker som «Må bytte passord» |
| Tekst | `--color-gray-900`, `--color-gray-700` | Vanlig tekst, hjelpetekst |
| Flater og linjer | `--color-gray-100` til `--color-gray-400` | Bakgrunn, tabellhoder, rammer |

- Hjelpetekst skal ha `--color-gray-700`. `--color-gray-500` har kontrast 3,3:1 mot sidebakgrunnen, og vanlig tekst trenger 4,5:1.
- Farge skal aldri være det eneste som bærer betydningen. Ta med tekst eller ikon.
- Feil vises med `--color-error-text`, ikke med merkefargen. Ellers ser feil og hovedhandlinger like ut.

## Knapper

| Type | Klasse | Når | Eksempler |
|---|---|---|---|
| Hoved | `btn btn-primary` | Handlingen skjemaet eller siden er til for | Lagre, Logg inn, Nytt ønske |
| Sekundær | `btn btn-secondary` | Andre valg, og Avbryt | Mine lister, Logg ut, Avbryt, Arkiver nå |
| Farlig | `btn btn-danger` (ny) | Sletter noe eller fjerner en tilkobling | Slett, Fjern tilkobling |
| Liten | legg til `btn-sm` | Knapper i tabellrader og lister | Løs, Forleng 7 dager |

- `btn-danger` har hvit bakgrunn med tekst og ramme i `--color-error-text`. Da skiller den seg fra den røde hovedknappen.
- Sletting som ikke kan angres, skal bekreftes. Knappen i bekreftelsen sier hva som skjer: «Slett ønsket», ikke «OK».
- Knappeteksten er et verb. «Lagre profil» er bedre enn «Send».
- Bruk `<button>` når noe skjer, og `<a>` når brukeren går til en annen side. En lenke som skal se ut som en knapp, får de samme `btn`-klassene.
- Hovedknappen står først, og Avbryt står etter.
- Når flere like kort står under hverandre, bruker handlingene i kortene `btn-secondary`. Ellers blir det én rød knapp per rad.

```html
<button type="submit" class="btn btn-primary">Lagre profil</button>
<button type="button" class="btn btn-secondary">Avbryt</button>
```

«Ta ønsket» i ønskevinduet er en ikonknapp med egen stil (`claim-button`) og følger ikke tabellen.

## Tekst

- Overskrifter på sider og i modaler bruker `--font-heading` (Merriweather). Alt annet bruker `--font-body` (Roboto).
- Størrelser hentes fra `--text-xs` til `--text-5xl`. Hver side har én `h1`.
- Skriv norsk, kort og direkte, med «du». Bare første ord har stor forbokstav.
- Feilmeldinger sier hva som er galt og hva brukeren kan gjøre.

## Avstand og form

- Avstander hentes fra `--space-1` til `--space-8`.
- Hjørner: `--radius-sm` på knapper og felt, `--radius-lg` på modaler og bilder, `--radius-pill` på merker.
- Skygger: `--shadow-sm` på kort, `--shadow-lg` på modaler.

## Skjemaer

- Hvert felt har en synlig `label`. En plassholder erstatter den ikke.
- Hjelpetekst og feil står rett under feltet. Bruk `profile-field` fra dashboardet som mønster.
- Felt med feil får `aria-invalid="true"` og `aria-describedby` som peker på feilteksten.
- Tekstfelt skal ha minst 16 px skrift på mobil. Ellers zoomer iPhone inn når feltet får fokus.

## Mobil og tilgjengelighet

- Lag mobilvisningen først. Menyen går over til PC-visning ved 980 px.
- Ikke fjern fokusrammen (`--focus-ring`).
- Ikoner som er knapper, trenger `aria-label`.
- Tekst skal ha kontrast på minst 4,5:1. Hvit tekst på `--color-primary` har 6,5:1.

## Avvik i dag

| Sted | Nå | Skal være |
|---|---|---|
| Dashboard: Lagre profil, Bytt passord | Blå | `btn-primary` |
| Dashboard: Legg til sikkerhetsnøkkel, Koble til Telegram | Blå | `btn-secondary` |
| Dashboard: Fjern tilkobling | Blå | `btn-danger` |
| Sikkerhetsnøkkel: Lagre navn | Blå | `btn-primary` |
| Logg inn, Opprett konto, Bytt passord | Uten knappeklasse | `btn-primary` |
| Bekreftelsesvindu: Send, Avbryt | Uten knappeklasse | `btn-danger` ved sletting, ellers `btn-primary`, og `btn-secondary` |
| Sikkerhetsnøkkel: Slett | Uten knappeklasse | `btn-danger` |
| Lister: Forleng 7 dager, Bruk igjen | Blå | `btn-secondary` |
| Toppmeny og sidemeny: Logg ut, Mine lister | Rød | `btn-secondary` |
| Admin: Lagre endringer | Blå | `btn-primary` |
| Admin: Generer lenke, Løs | Blå | `btn-secondary` |
| Admin: Slett, Koble fra | Rød | `btn-danger` |
| Admin: valgt forslagsfilter | Blå | `list-filter-pill active` |
| `.form-error-text` | `--color-primary` | `--color-error-text` |
| `.form-hint-text`, `.wished-by` | `--color-gray-500` | `--color-gray-700` |

`btn-danger` finnes ikke i `main.css` ennå. Når avvikene er rettet, kan `btn-accent` og dette avsnittet fjernes.
