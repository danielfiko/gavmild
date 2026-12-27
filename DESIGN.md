# Designguide for Gavmild

Denne guiden sier hvordan sidene skal se ut. Den bygger på variablene i `app/static/css/main.css`.

## Det viktigste

1. **Knapper er røde eller hvite.** Rød er handlingen vi venter at brukeren tar. Hvit med grå ramme er alt annet.
2. **Blått er ikke en knappefarge.** Blått betyr lenke, fokus eller informasjon.
3. **Høyst én rød knapp per skjema, kort eller modal.**
4. **Bruk variablene.** Ikke skriv fargekoder rett i regler, maler eller JavaScript.

## Farger

| Rolle | Variabel | Brukes til |
|---|---|---|
| Merkefarge | `--color-primary` | Hovedknapper, bunnlinja på mobil, valgt filter og valgt side |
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
| Sekundær | `btn btn-secondary` | Andre valg, og Avbryt | Ny liste, Logg ut, Avbryt, Velg flere |
| Farlig | `btn btn-danger` | Sletter noe eller fjerner en tilkobling | Slett, Fjern tilkobling |
| Ikon | legg til `btn-icon` | Knapper med bare et ikon | Vis eller skjul tatte ønsker |
| Liten | legg til `btn-sm` | Bare knapper i tabellrader | Løs, Koble fra |

- Knapper, valgmenyer, tekstfelt og filtre har samme høyde (`--control-height`), hjørner (`--radius-sm`), skriftstørrelse og 1 px ramme. Ikke lag egne størrelser.
- Filtre (`list-filter-pill`) og knapper som er slått på (`aria-pressed="true"`), er lys røde med rød tekst, som valgt side i menyen.
- `btn-danger` har hvit bakgrunn med tekst og ramme i `--color-error-text`. Da skiller den seg fra den røde hovedknappen.
- Sletting som kan angres, skjer med en gang. En `toast` nederst sier hva som skjedde, og har knappen «Angre».
- Sletting som ikke kan angres, skal bekreftes. Knappen i bekreftelsen sier hva som skjer: «Slett nøkkelen», ikke «OK».
- Knappeteksten er et verb. «Lagre profil» er bedre enn «Send».
- Bruk `<button>` når noe skjer, og `<a>` når brukeren går til en annen side. En lenke som skal se ut som en knapp, får de samme `btn`-klassene.
- Hovedknappen står først, og Avbryt står etter.
- Når flere like kort står under hverandre, bruker handlingene i kortene `btn-secondary`. Ellers blir det én rød knapp per rad.

```html
<button type="submit" class="btn btn-primary">Lagre profil</button>
<button type="button" class="btn btn-secondary">Avbryt</button>
```

## Tekst

- Overskrifter på sider og i modaler bruker `--font-heading` (Merriweather). Alt annet bruker `--font-body` (Roboto).
- Størrelser hentes fra `--text-xs` til `--text-5xl`. Hver side har én `h1`.
- Skriv norsk, kort og direkte, med «du». Bare første ord har stor forbokstav.
- Feilmeldinger sier hva som er galt og hva brukeren kan gjøre.

## Avstand og form

- Avstander hentes fra `--space-1` til `--space-8`.
- Hjørner: `--radius-sm` på knapper og felt, `--radius-lg` på modaler og bilder, `--radius-pill` på merker.
- Skygger: `--shadow-sm` på kort, `--shadow-lg` på modaler.
- Kort er hvite med `--radius-lg` og ligger på den grå sidebakgrunnen.

## Meny

- Hvert punkt bruker `nav-link` med ikon eller `avatar` foran teksten, og er minst 44 px høyt.
- Vis personer med makroen `avatar` i `layouts/avatar.html`. Den viser profilbildet, eller forbokstaven når brukeren ikke har bilde.
- Siden brukeren er på, får `aria-current="page"`. Det gir rød tekst på lys rød bakgrunn.
- På PC starter menyen på linje med innholdet under sideoverskriften, som ønskekortene på forsiden.
- Handlinger ligger øverst som knapper. Alt annet i menyen er lenker.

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
