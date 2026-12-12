# Gym Planner on AWS – step by step

Goal: the app runs at an HTTPS address. Friends create their own account there and get their own
exercises, training plans and training log. On an iPhone it starts like an app via "Add to Home Screen".

```
Phone / browser ──HTTPS──► Lightsail server (Ubuntu, Docker)
                             ├─ Caddy  (HTTPS certificate, forwards requests)
                             └─ App    (Streamlit, data per account in /data/users/<id>/)
                  ◄─login──► Amazon Cognito (accounts, sign-up, forgotten password)
```

| Component | Purpose | Cost |
|---|---|---|
| Amazon Lightsail, 2 GB RAM | the server the app runs on | $12/month, the first 3 months free |
| Amazon Cognito | accounts and the login page | free for a few users |
| Domain (optional) | a nice address such as `gym.yourname.com` | about €10–15/year; without a domain `…sslip.io` works |

Why not App Runner? Streamlit needs WebSockets, and App Runner does not support them. Hence a small
server with Docker.

Time needed: about 1 hour.

---

## Step 1 – Choose the region

In the AWS console, top right, choose the region **Europe (Frankfurt) eu-central-1**. The server and
Cognito should be in the same region.

## Step 2 – Create the server (Lightsail)

1. Open **Lightsail** in the console (search box at the top: "Lightsail").
2. **Create instance**:
   - Platform: **Linux/Unix**
   - Blueprint: **OS Only → Ubuntu 24.04 LTS**
   - Plan: **2 GB RAM** ($12/month, "Dual-stack" with a public IPv4 address)
   - Name: `gym-planner`
   - **Create instance**
3. **Static IP address:** Lightsail → **Networking → Create static IP** → attach it to the instance
   `gym-planner` → name `gym-planner-ip` → **Create**. Note the IP, e.g. `3.120.45.67`.
4. **Firewall:** instance `gym-planner` → tab **Networking** → **IPv4 Firewall → Add rule** →
   application **HTTPS** (port 443) → **Create**. SSH (22) and HTTP (80) are already open.

## Step 3 – Choose the address

The app needs a name under which it can be reached. The HTTPS certificate and the login depend on this
name.

- **Without a domain of your own (quick, free):** the IP with dashes + `.sslip.io`.
  `3.120.45.67` becomes **`3-120-45-67.sslip.io`**. This works without any setup.
- **With your own domain:** at your domain provider create an **A record**, e.g. `gym.yourname.com`
  → the static IP from step 2. Domains can also be bought in AWS at **Route 53**.

Below, **`YOUR-ADDRESS`** stands for this name, without `https://`.

## Step 4 – Set up accounts with Cognito

1. Open **Cognito** in the console → **User pools → Create user pool**.
2. In the wizard "Set up resources for your application":
   - Application type: **Traditional web application**
   - Name your application: `gym-planner`
   - Options for sign-in identifiers: **Email**
   - Self-registration: **Enable self-registration** (so that friends can create accounts themselves)
   - Required attributes for sign-up: **email**
   - Add a return URL: **`https://YOUR-ADDRESS/oauth2callback`**
   - **Create user directory**
3. Open the new user pool and note:
   - **User pool ID** (overview), e.g. `eu-central-1_AbC123xyz`
4. On the left **App clients** → open `gym-planner` and note:
   - **Client ID**
   - **Client secret** (click "Show client secret")
5. In the app client, tab **Login pages** → **Managed login pages configuration → Edit**, check or set:
   - Allowed callback URLs: `https://YOUR-ADDRESS/oauth2callback`
   - Allowed sign-out URLs: `https://YOUR-ADDRESS`
   - OAuth 2.0 grant types: **Authorization code grant**
   - OpenID Connect scopes: **OpenID**, **Email**, **Profile**
   - **Save changes**
6. On the left **Branding → Managed login**: if there is no style for the app client `gym-planner` yet,
   **Create a style** → choose the app client `gym-planner` → **Create**. Otherwise the login page shows
   an error.

Note: Cognito sends the confirmation codes itself, up to 50 emails per day. That is enough for a group of
friends.

## Step 5 – Set up the server

1. In Lightsail click **Connect using SSH** on the instance. A terminal opens in the browser.
2. Install Docker and Git:
   ```bash
   sudo apt-get update
   sudo apt-get install -y docker.io docker-compose-v2 git
   sudo usermod -aG docker ubuntu
   exit
   ```
   Then **Connect using SSH** again so that the Docker permission applies.
3. Get the code:
   ```bash
   git clone https://github.com/BgDaniel/gym-schedule-optimizer.git
   cd gym-schedule-optimizer
   ```
   (The repository is public. If it becomes private later, the server needs a deploy key:
   GitHub → repository → Settings → Deploy keys.)

## Step 6 – Enter the address and login data

1. Address:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Enter `DOMAIN=YOUR-ADDRESS` (without `https://`), save with **Ctrl+O, Enter, Ctrl+X**.
2. Create a random secret for the login cookies and copy it:
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
3. Login data:
   ```bash
   cp deploy/secrets.toml.example deploy/secrets.toml
   nano deploy/secrets.toml
   ```
   Fill in:
   ```toml
   [auth]
   redirect_uri = "https://YOUR-ADDRESS/oauth2callback"
   cookie_secret = "the secret from point 2"
   client_id = "Client ID from step 4"
   client_secret = "Client secret from step 4"
   server_metadata_url = "https://cognito-idp.eu-central-1.amazonaws.com/USER-POOL-ID/.well-known/openid-configuration"
   ```
   Put the **user pool ID** into `server_metadata_url`, e.g.
   `https://cognito-idp.eu-central-1.amazonaws.com/eu-central-1_AbC123xyz/.well-known/openid-configuration`.

Both files stay on the server only; they are listed in `.gitignore`.

## Step 7 – Start

```bash
docker compose up -d --build
docker compose logs -f
```

The first start takes a few minutes (building the image). It is done when Caddy reports that it got the
certificate ("certificate obtained successfully"). Leave the logs with **Ctrl+C**; the app keeps running
and starts by itself after a server restart.

## Step 8 – Test

1. Open `https://YOUR-ADDRESS` → **Log in / create account**.
2. On the Cognito page **Sign up** → email and password → enter the code from the email.
3. You land in the app; bottom left it says "Signed in as …".

Every new account starts with a copy of the exercise list, settings and plans from the repository
(`data/`) and plans from the current week on.

## Step 9 – Invite friends

Send the link `https://YOUR-ADDRESS`. On an iPhone open it in **Safari** → **Share** →
**Add to Home Screen**. The app then starts from the home screen like a normal app.

---

## Maintenance

**Install a new version** (after changes were pushed to `main`):
```bash
cd ~/gym-schedule-optimizer
git pull
docker compose up -d --build
```
The accounts' data lives in the Docker volume `gym-data` and is kept.

**Backup:** Lightsail → instance → tab **Snapshots** → **Enable automatic snapshots**. This backs up the
whole server daily, including all accounts (a few cents per month).

**Take over your own existing data:** after your first login your account has a folder under
`/data/users/<id>`:
```bash
docker compose exec app ls /data/users
```
You can copy your files (e.g. `training_log.sqlite` from your PC) into it with `docker compose cp`.

**View logs:** `docker compose logs -f app` or `docker compose logs -f caddy`.

## Troubleshooting

| Problem | Cause / solution |
|---|---|
| Browser reports an insecure certificate / page does not load | Open port 443 in the Lightsail firewall (step 2.4); with your own domain check that the A record points to the static IP. `docker compose logs caddy` shows the reason. |
| Cognito: "redirect_mismatch" | The callback URL in Cognito (step 4.5) and `redirect_uri` in `deploy/secrets.toml` must be exactly the same, including `https://` and `/oauth2callback`. |
| Cognito page shows "Login pages unavailable" | Step 4.6: create a managed login style for the app client. |
| The app shows an error about `secrets.toml` | `deploy/secrets.toml` is missing or badly formatted; after fixing it run `docker compose restart app`. |
| Logging out and in again works without a password | Intended: "Log out" only logs out of the app, the Cognito login stays valid for a while. |

## Local development

Without `.streamlit/secrets.toml` the app runs locally as before, without accounts, on `data/`. With
`GYM_DEV_USER=alice` a logged-in user can be simulated (own folder under `data/users/alice/`, no login).
