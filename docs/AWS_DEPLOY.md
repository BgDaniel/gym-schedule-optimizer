# Gym Planner auf AWS – Schritt für Schritt

Ziel: Die App läuft unter einer HTTPS-Adresse. Freunde legen dort selbst ein Konto an und haben eigene
Übungen, Trainingspläne und ein eigenes Trainingsprotokoll. Auf dem iPhone wird sie über
„Zum Home-Bildschirm“ wie eine App gestartet.

```
Handy / Browser ──HTTPS──► Lightsail-Server (Ubuntu, Docker)
                             ├─ Caddy  (HTTPS-Zertifikat, leitet weiter)
                             └─ App    (Streamlit, Daten pro Konto in /data/users/<id>/)
                  ◄─Login──► Amazon Cognito (Konten, Registrierung, Passwort vergessen)
```

| Baustein | Wofür | Kosten |
|---|---|---|
| Amazon Lightsail, 2 GB RAM | der Server, auf dem die App läuft | 12 $/Monat, die ersten 3 Monate gratis |
| Amazon Cognito | Konten und Login-Seite | für wenige Nutzer kostenlos |
| Domain (optional) | eine schöne Adresse wie `gym.deinname.de` | ca. 10–15 €/Jahr; ohne Domain geht `…sslip.io` |

Warum nicht App Runner? Streamlit braucht WebSockets, und die unterstützt App Runner nicht. Deshalb ein
kleiner Server mit Docker.

Zeitbedarf: etwa 1 Stunde.

---

## Schritt 1 – Region festlegen

In der AWS-Konsole oben rechts die Region **Europe (Frankfurt) eu-central-1** wählen. Server und Cognito
sollten in derselben Region liegen.

## Schritt 2 – Server anlegen (Lightsail)

1. In der Konsole **Lightsail** öffnen (Suchfeld oben: „Lightsail“).
2. **Create instance**:
   - Platform: **Linux/Unix**
   - Blueprint: **OS Only → Ubuntu 24.04 LTS**
   - Plan: **2 GB RAM** (12 $/Monat, „Dual-stack“ mit öffentlicher IPv4-Adresse)
   - Name: `gym-planner`
   - **Create instance**
3. **Feste IP-Adresse:** Lightsail → **Networking → Create static IP** → der Instanz `gym-planner`
   zuordnen → Name `gym-planner-ip` → **Create**. Die IP notieren, z. B. `3.120.45.67`.
4. **Firewall:** Instanz `gym-planner` → Tab **Networking** → **IPv4 Firewall → Add rule** →
   Application **HTTPS** (Port 443) → **Create**. SSH (22) und HTTP (80) sind schon offen.

## Schritt 3 – Adresse festlegen

Die App braucht einen Namen, unter dem sie erreichbar ist. Das HTTPS-Zertifikat und der Login
hängen an diesem Namen.

- **Ohne eigene Domain (schnell, kostenlos):** Die IP mit Bindestrichen + `.sslip.io`.
  Aus `3.120.45.67` wird **`3-120-45-67.sslip.io`**. Das funktioniert ohne Einrichtung.
- **Mit eigener Domain:** Beim Domain-Anbieter einen **A-Record** anlegen, z. B. `gym.deinname.de`
  → feste IP aus Schritt 2. Eine Domain kann man auch in AWS bei **Route 53** kaufen.

Im Folgenden steht **`DEINE-ADRESSE`** für diesen Namen, ohne `https://`.

## Schritt 4 – Konten mit Cognito einrichten

1. In der Konsole **Cognito** öffnen → **User pools → Create user pool**.
2. Im Assistenten „Set up resources for your application“:
   - Application type: **Traditional web application**
   - Name your application: `gym-planner`
   - Options for sign-in identifiers: **Email**
   - Self-registration: **Enable self-registration** (damit Freunde selbst Konten anlegen können)
   - Required attributes for sign-up: **email**
   - Add a return URL: **`https://DEINE-ADRESSE/oauth2callback`**
   - **Create user directory**
3. Den neuen User Pool öffnen und notieren:
   - **User pool ID** (Übersicht), z. B. `eu-central-1_AbC123xyz`
4. Links **App clients** → `gym-planner` öffnen und notieren:
   - **Client ID**
   - **Client secret** (auf „Show client secret“ klicken)
5. Im App-Client den Tab **Login pages** → **Managed login pages configuration → Edit**, prüfen bzw. setzen:
   - Allowed callback URLs: `https://DEINE-ADRESSE/oauth2callback`
   - Allowed sign-out URLs: `https://DEINE-ADRESSE`
   - OAuth 2.0 grant types: **Authorization code grant**
   - OpenID Connect scopes: **OpenID**, **Email**, **Profile**
   - **Save changes**
6. Links **Branding → Managed login**: Wenn dort noch kein Stil für den App-Client `gym-planner`
   steht, **Create a style** → App-Client `gym-planner` wählen → **Create**. Sonst zeigt die
   Login-Seite einen Fehler.

Hinweis: Cognito verschickt die Bestätigungscodes selbst, bis zu 50 E-Mails pro Tag. Für einen
Freundeskreis reicht das.

## Schritt 5 – Server einrichten

1. In Lightsail bei der Instanz auf **Connect using SSH** klicken. Es öffnet sich ein Terminal im Browser.
2. Docker und Git installieren:
   ```bash
   sudo apt-get update
   sudo apt-get install -y docker.io docker-compose-v2 git
   sudo usermod -aG docker ubuntu
   exit
   ```
   Danach erneut **Connect using SSH**, damit die Docker-Berechtigung gilt.
3. Den Code holen:
   ```bash
   git clone https://github.com/BgDaniel/gym-schedule-optimizer.git
   cd gym-schedule-optimizer
   ```
   (Das Repository ist öffentlich. Wird es später privat, braucht der Server einen Deploy-Key:
   GitHub → Repository → Settings → Deploy keys.)

## Schritt 6 – Adresse und Login-Daten eintragen

1. Adresse:
   ```bash
   cp .env.example .env
   nano .env
   ```
   `DOMAIN=DEINE-ADRESSE` eintragen (ohne `https://`), speichern mit **Strg+O, Enter, Strg+X**.
2. Ein zufälliges Geheimnis für die Login-Cookies erzeugen und kopieren:
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
3. Login-Daten:
   ```bash
   cp deploy/secrets.toml.example deploy/secrets.toml
   nano deploy/secrets.toml
   ```
   Ausfüllen:
   ```toml
   [auth]
   redirect_uri = "https://DEINE-ADRESSE/oauth2callback"
   cookie_secret = "das Geheimnis aus Punkt 2"
   client_id = "Client ID aus Schritt 4"
   client_secret = "Client secret aus Schritt 4"
   server_metadata_url = "https://cognito-idp.eu-central-1.amazonaws.com/USER-POOL-ID/.well-known/openid-configuration"
   ```
   In `server_metadata_url` die **User pool ID** einsetzen, z. B.
   `https://cognito-idp.eu-central-1.amazonaws.com/eu-central-1_AbC123xyz/.well-known/openid-configuration`.

Beide Dateien bleiben nur auf dem Server; sie stehen in `.gitignore`.

## Schritt 7 – Starten

```bash
docker compose up -d --build
docker compose logs -f
```

Der erste Start dauert einige Minuten (Image bauen). Fertig ist er, wenn Caddy meldet, dass das
Zertifikat erhalten wurde („certificate obtained successfully“). Mit **Strg+C** die Logs verlassen;
die App läuft weiter und startet nach einem Neustart des Servers von selbst.

## Schritt 8 – Testen

1. `https://DEINE-ADRESSE` öffnen → **Log in / create account**.
2. Auf der Cognito-Seite **Sign up** → E-Mail und Passwort → Code aus der E-Mail eingeben.
3. Du landest in der App; links unten steht „Signed in as …“.

Jedes neue Konto startet mit einer Kopie der Übungsliste, der Einstellungen und Pläne aus dem
Repository (`data/`) und plant ab der aktuellen Woche.

## Schritt 9 – Freunde einladen

Den Link `https://DEINE-ADRESSE` schicken. Auf dem iPhone in **Safari** öffnen → **Teilen** →
**Zum Home-Bildschirm**. Dann startet die App wie eine normale App vom Home-Bildschirm.

---

## Pflege

**Neue Version einspielen** (nachdem Änderungen auf `main` gepusht sind):
```bash
cd ~/gym-schedule-optimizer
git pull
docker compose up -d --build
```
Die Daten der Konten liegen im Docker-Volume `gym-data` und bleiben dabei erhalten.

**Sicherung:** Lightsail → Instanz → Tab **Snapshots** → **Enable automatic snapshots**. Das sichert den
ganzen Server täglich, inklusive aller Konten (kostet ein paar Cent pro Monat).

**Eigene bisherige Daten übernehmen:** Nach deiner ersten Anmeldung hat dein Konto einen Ordner unter
`/data/users/<id>`:
```bash
docker compose exec app ls /data/users
```
Deine Dateien (z. B. `training_log.sqlite` vom PC) kannst du mit `docker compose cp` hineinkopieren.

**Logs ansehen:** `docker compose logs -f app` bzw. `docker compose logs -f caddy`.

## Wenn etwas nicht klappt

| Problem | Ursache / Lösung |
|---|---|
| Browser meldet unsicheres Zertifikat / Seite lädt nicht | Port 443 in der Lightsail-Firewall freigeben (Schritt 2.4); bei eigener Domain prüfen, ob der A-Record auf die feste IP zeigt. `docker compose logs caddy` zeigt den Grund. |
| Cognito: „redirect_mismatch“ | Die Callback-URL in Cognito (Schritt 4.5) und `redirect_uri` in `deploy/secrets.toml` müssen exakt gleich sein, inklusive `https://` und `/oauth2callback`. |
| Cognito-Seite zeigt „Login pages unavailable“ | Schritt 4.6: einen Managed-login-Stil für den App-Client anlegen. |
| App zeigt einen Fehler zu `secrets.toml` | `deploy/secrets.toml` fehlt oder ist falsch formatiert; nach dem Korrigieren `docker compose restart app`. |
| Abmelden und wieder Anmelden geht ohne Passwort | So gewollt: „Log out“ meldet nur von der App ab, die Cognito-Anmeldung bleibt eine Weile gültig. |

## Lokal weiterentwickeln

Ohne `.streamlit/secrets.toml` läuft die App lokal wie bisher ohne Konten auf `data/`. Mit
`GYM_DEV_USER=alice` lässt sich ein angemeldeter Benutzer simulieren (eigener Ordner unter
`data/users/alice/`, kein Login).
