# Free deployment guide: Oracle Cloud + DuckDNS + Caddy

This guide deploys the full Equipment Booking Assistant on one Oracle Cloud Always Free VM. Docker Compose runs PostgreSQL, the MCP booking service, the FastAPI chat API, Streamlit, database migrations, and LangGraph checkpoint setup. DuckDNS supplies a free subdomain; Caddy serves the app over HTTPS.

The examples use Ubuntu 24.04 ARM64 and DuckDNS. Provider quotas and account requirements can change; check the current free-tier pages before creating resources. Oracle's Always Free Ampere A1 allowance is currently up to 2 OCPUs and 12 GB RAM, but free capacity may not be available in every region and idle compute can be reclaimed. This is suitable for a personal demo, not a guaranteed production service.

## What you need

- An Oracle Cloud account and an SSH key pair.
- A GitHub repository containing this project. Use a private repo if it contains organization-specific information.
- A free DuckDNS account and a subdomain, such as `equipment-demo.duckdns.org`.
- An LLM API key for a provider supported by this app. Some providers may offer a free API allowance, but quotas and model availability change. The selected model must support tool calling. The API provider may impose limits or charge for usage.
- A terminal on your computer.

## 1. Create the Always Free VM

In the Oracle Cloud Console:

1. Create a VM in your tenancy's **home region**.
2. Choose an Ubuntu 24.04 image for **ARM64/Ampere A1** and make sure the console marks the shape Always Free eligible. Start with 1 OCPU and 6 GB memory; the app and database share this VM.
3. Use a public subnet and assign a public IPv4 address. Save the IP address and download/save the SSH private key securely.
4. In the VM's Network Security Group or subnet Security List, add ingress rules:

   | Protocol | Port | Source |
   | --- | ---: | --- |
   | TCP | 22 | Your current public IP, if possible |
   | TCP | 80 | `0.0.0.0/0` |
   | TCP | 443 | `0.0.0.0/0` |

   Do not add public rules for ports 5432 (PostgreSQL), 8000 (MCP), 8001 (FastAPI), or 8501 (Streamlit). The guide binds Streamlit to localhost and exposes it through Caddy on HTTPS.

If Oracle reports that no A1 capacity is available, try again later or a different availability domain in your home region. Do not select a paid shape by accident.

## 2. Point a free DuckDNS name to the VM

1. Sign in at [DuckDNS](https://www.duckdns.org/), create a subdomain, and note the token shown on your account page.
2. Set the subdomain's IPv4 address to the VM public IP. For example, if the chosen name is `equipment-demo`, the full hostname is `equipment-demo.duckdns.org`.
3. From your computer, check that DNS resolves to the VM:

   ```bash
   nslookup equipment-demo.duckdns.org
   ```

   Replace the example hostname with yours. If the returned address is not the VM IP yet, wait for DNS to update before proceeding.

If the VM IP changes, update DuckDNS. To have the VM refresh the record periodically, after logging into the VM create a private updater script. Replace both placeholders first:

```bash
mkdir -p "$HOME/duckdns"
chmod 700 "$HOME/duckdns"
cat > "$HOME/duckdns/update.sh" <<'EOF'
#!/bin/sh
curl -fsS 'https://www.duckdns.org/update?domains=YOUR_SUBDOMAIN&token=YOUR_DUCKDNS_TOKEN&ip=' \
  -o "$HOME/duckdns/update.log"
EOF
chmod 700 "$HOME/duckdns/update.sh"
"$HOME/duckdns/update.sh"
```

Use only the subdomain prefix for `YOUR_SUBDOMAIN` (for example, `equipment-demo`, not the full `.duckdns.org` name). Keep the token private. Add a cron entry with `crontab -e` to refresh every five minutes:

```cron
*/5 * * * * /home/ubuntu/duckdns/update.sh >/dev/null 2>&1
```

If your VM username is not `ubuntu`, replace `/home/ubuntu` with that user's home directory.

## 3. SSH into the VM and install Docker Compose

On your computer, set the downloaded SSH key's permissions, then connect. Replace the key filename and public IP:

```bash
chmod 600 ~/Downloads/oci-key.key
ssh -i ~/Downloads/oci-key.key ubuntu@YOUR_VM_PUBLIC_IP
```

On the VM, install Docker Engine from Docker's Ubuntu repository. These commands support the ARM64 architecture used by Ampere A1:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

Docker's official install instructions are at [docs.docker.com/engine/install/ubuntu](https://docs.docker.com/engine/install/ubuntu/).

## 4. Install Caddy for HTTPS

Make sure DuckDNS resolves to this VM and that ingress ports 80 and 443 are allowed before proceeding. Install Caddy from its official Ubuntu package repository:

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl gnupg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg
sudo chmod o+r /etc/apt/sources.list.d/caddy-stable.list
sudo apt update
sudo apt install -y caddy
```

The official instructions are at [caddyserver.com/docs/install](https://caddyserver.com/docs/install).

Do not configure the proxy yet. First start Streamlit on localhost in the next steps; then add the Caddy site and reload it.

## 5. Get the project onto the VM

Install Git and clone your repository. Replace the URL with your repository's clone URL:

```bash
sudo apt-get install -y git
git clone https://github.com/YOUR_GITHUB_NAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

For a private repository, configure SSH access to GitHub or another secure Git authentication method. Do not put a personal access token directly into a clone URL or this document.

## 6. Configure production environment values

Create the environment file and restrict its permissions:

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32
```

Generate four separate values: one each for the admin, MCP, and app database passwords, plus one for `MCP_AUTH_TOKEN`. Edit `.env`:

```bash
nano .env
```

Set these values:

- `POSTGRES_PASSWORD`, `MCP_DB_PASSWORD`, and `APP_DB_PASSWORD`: use different strong passwords made only of URL-safe letters and digits. The same values must appear in their corresponding database URLs below.
- `MIGRATION_DATABASE_URL`: use the admin username/password and keep the host as `db`.
- `DATABASE_URL`: use the MCP username/password and keep the host as `db`.
- `APP_DATABASE_URL` and `CHECKPOINT_DATABASE_URL`: use the app username/password and keep the host as `db`.
- `MCP_AUTH_TOKEN`: a unique random secret.
- `MODEL_PROVIDER` and the matching provider API key. For Gemini from Google AI Studio, set `MODEL_PROVIDER=gemini`, fill `GEMINI_API_KEY`, and set `MODEL_NAME` to a currently available tool-calling model (for example, `gemini-3.8-flash`). Check the provider's current model list and quota; model IDs and free quotas can change.
- `APP_TIMEZONE=Asia/Kolkata` if that is the timezone your users need.

Keep each database password identical in the relevant URL. The example uses simple URL-safe passwords to avoid URL-encoding issues. Do not commit `.env` to GitHub.

## 7. Restrict Streamlit to the VM and start the stack

Edit `docker-compose.yml`:

```bash
nano docker-compose.yml
```

Under the `app` service, change the port mapping from:

```yaml
      - "8501:8501"
```

to:

```yaml
      - "127.0.0.1:8501:8501"
```

This makes Streamlit reachable by Caddy on the VM, while keeping port 8501 off the public interface. The FastAPI chat API, MCP service, and PostgreSQL have no public port mappings in the provided Compose file.

Validate the Compose configuration and start the services:

```bash
sudo docker compose config
sudo docker compose up --build -d
sudo docker compose ps
```

The first build may take several minutes. Wait until the `db`, `mcp`, `api`, and `app` services are healthy and the migration service has completed:

```bash
sudo docker compose logs --tail=100 migrate mcp api app
```

Initialize the demo inventory (optional):

```bash
sudo docker compose run --rm migrate uv run python scripts/seed_equipment.py
```

## 8. Configure Caddy and open the app

Replace the Caddy config with your real DuckDNS hostname:

```bash
sudo tee /etc/caddy/Caddyfile >/dev/null <<'EOF'
equipment-demo.duckdns.org {
    reverse_proxy localhost:8501
}
EOF
```

Then validate and reload Caddy:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
sudo systemctl status caddy --no-pager
```

Open `https://equipment-demo.duckdns.org` in your browser, replacing it with your hostname. Caddy will request and renew the HTTPS certificate automatically when DNS and ports 80/443 are reachable.

## 9. Verify and troubleshoot

Check service state and recent logs:

```bash
sudo docker compose ps
sudo docker compose logs --tail=100 app api mcp db
sudo journalctl -u caddy -n 100 --no-pager
```

Common problems:

- **Site does not load:** verify the DuckDNS A record points to this VM; check Oracle ingress rules and host firewall for ports 80/443; check `systemctl status caddy`.
- **Caddy cannot get a certificate:** DNS must resolve publicly to the VM and inbound ports 80 and 443 must reach it. Check Caddy logs, then retry after fixing DNS/firewall.
- **App reports a database error:** compare `.env` database passwords against all three URLs, and check `docker compose logs db migrate app`.
- **Chat model errors or has no tools:** check that the selected provider key is valid and the chosen model supports tool calls. Review the provider's current limits.
- **Container build fails on A1:** confirm the VM image is ARM64 and that Docker is running; check available disk space with `df -h` and memory with `free -h`.

## 10. Updating and backing up

To deploy a later version from Git:

```bash
cd YOUR_REPOSITORY
git pull
sudo docker compose up --build -d
sudo docker compose ps
```

The Compose database volume persists through ordinary restarts and rebuilds. **Never run `docker compose down -v` unless you intend to delete the database and conversation data.**

Make periodic database backups and copy them off the VM. For the default `.env.example` admin username:

```bash
mkdir -p "$HOME/backups"
sudo docker compose exec -T db pg_dump -U equipment_admin -d equipment_booking \
  > "$HOME/backups/equipment_booking-$(date +%F-%H%M).sql"
```

If you changed `POSTGRES_USER` or `POSTGRES_DB`, use those values instead. Download the backup to your computer or store it in another private location; a backup kept only on this VM will not help if the VM or disk is lost.

## Free-tier and security notes

- DuckDNS gives a free subdomain, not a custom `.com` domain. A changing VM IP requires a DNS update; the updater above handles that.
- Oracle Always Free capacity is not guaranteed. Oracle documents that Always Free compute below certain utilization levels may be reclaimed. Keep copies of the database backups off the VM.
- LLM API access is separate from hosting. A free model/API allowance can be limited or changed by its provider.
- The current app uses one shared UI password. It is intended as a single-organization demo and does not provide individual user accounts or per-user reservation permissions. Avoid putting sensitive real user data in a public demo.
- Keep the MCP port and PostgreSQL port private. Never publish `.env`, API keys, SSH private keys, or DuckDNS tokens.

## Official references

- [Oracle Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Caddy installation](https://caddyserver.com/docs/install)
- [DuckDNS update instructions](https://www.duckdns.org/install.jsp)
