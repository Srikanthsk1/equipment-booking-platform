# Deploying the app on AWS EC2 with Docker Compose

This guide describes the EC2 setup with the repository's Docker Compose stack, DuckDNS for a hostname, and Nginx as an HTTPS reverse proxy for Streamlit. FastAPI, the MCP server, and PostgreSQL run as supporting services. Nginx is installed on the EC2 host; it is not an application container or part of this repository's Compose services.

## Cost and Free Tier notes

AWS Free Tier eligibility depends on account age, account plan, eligible instance types, credits, and usage. Review [AWS Free Tier details](https://aws.amazon.com/free/) and [EC2 Free Tier usage rules](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html) before launching. This app runs several containers plus PostgreSQL, so a small instance may run short of memory. The instance, storage, public IPv4, data transfer, and model API may incur charges. Monitor AWS Billing and configure a budget alert.

## 1. Launch and connect to EC2

In the AWS Console, launch an Ubuntu Server 24.04 LTS EC2 instance. Select an instance type and EBS volume after checking their eligibility and estimated cost in the console. Create or select an SSH key pair.

In the instance security group, allow SSH (TCP 22) from your own public IP and HTTP (TCP 80) and HTTPS (TCP 443) from the internet. Do not add inbound rules for ports 5432, 8000, 8001, 8081, or 8501. The project has no end-user login, so the app should be reached through HTTPS and access should be limited to your audience where possible.

Connect from your computer, substituting your key path and EC2 public IP:

```sh
chmod 600 ~/Downloads/aws-key.pem
ssh -i ~/Downloads/aws-key.pem ubuntu@YOUR_EC2_PUBLIC_IP
```

## 2. Install Docker Compose and Git

On the EC2 instance, install Docker Engine and the Compose plugin using Docker's official Ubuntu repository:

```sh
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo \"${UBUNTU_CODENAME:-$VERSION_CODENAME}\") stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin git
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

Official instructions: [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/).

## 3. Clone the project and configure `.env`

Clone your repository and enter its directory:

```sh
git clone YOUR_REPOSITORY_CLONE_URL equipment-booking-platform
cd equipment-booking-platform
cp .env.example .env
chmod 600 .env
nano .env
```

Configure the PostgreSQL administrator, MCP, and app/checkpoint passwords, and update their connection URLs consistently. Use separate strong passwords made of URL-safe letters and digits, or percent-encode reserved characters in the URLs. Generate a unique `MCP_AUTH_TOKEN`. Set `MODEL_PROVIDER=groq`, choose a current tool-calling `MODEL_NAME`, and set `GROQ_API_KEY` to a valid key from Groq. Keep only one occurrence of each variable in `.env`; remove duplicate entries. Never put real credentials in this Markdown file, source control, screenshots, or chat messages.

The URLs in Compose must use the hostname `db`, and the MCP URL must use `http://mcp:8000/mcp`, because these services communicate over the private Compose network. `OLLAMA_BASE_URL` is not used for Groq; it is relevant only if Ollama is configured and reachable from the EC2 host.

If a key or password has already been shared outside the EC2 host, treat it as exposed: revoke the Groq key and create another; replace the MCP token; and rotate database credentials. For an existing database volume, changing `.env` alone does not change the PostgreSQL administrator password. The database role itself must be changed too. The bootstrap job updates MCP and app role passwords from its configured environment. Do not remove the database volume unless you are prepared to lose reservations and conversations stored there.

## 4. Start the Compose services

Check the Compose configuration and build/start the stack:

```sh
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
```

The stack starts PostgreSQL, applies database migrations and checkpoint setup, then runs the MCP service, FastAPI, and Streamlit. Check startup logs if a service does not become healthy:

```sh
sudo docker compose logs --tail=100 migrate db mcp api app
```

The Compose file publishes Streamlit on host port 8501. It publishes FastAPI on host loopback port 8081, PostgreSQL on host loopback port 5433, and does not publish MCP. The container's FastAPI port 8001 is internal to the Compose network; it does not need its own AWS inbound rule.

## 5. Point DuckDNS at EC2

Create a DuckDNS account and a subdomain at [duckdns.org](https://www.duckdns.org/). Copy the account token privately. In the DuckDNS page, set the subdomain's IPv4 address to the EC2 public IPv4 address. Check that it resolves before requesting an HTTPS certificate:

```sh
nslookup YOUR_SUBDOMAIN.duckdns.org
```

If the EC2 public address changes after a stop/start, update DuckDNS. To refresh it periodically from the instance, save a private updater script (replace placeholders; do not paste the token into this guide):

```sh
mkdir -p "$HOME/duckdns"
chmod 700 "$HOME/duckdns"
cat > "$HOME/duckdns/update.sh" <<'EOF'
#!/bin/sh
curl -fsS 'https://www.duckdns.org/update?domains=YOUR_SUBDOMAIN&token=YOUR_DUCKDNS_TOKEN&ip=' \
  -o "$HOME/duckdns/update-response.txt"
EOF
chmod 700 "$HOME/duckdns/update.sh"
"$HOME/duckdns/update.sh"
cat "$HOME/duckdns/update-response.txt"
```

Use the subdomain label only for `YOUR_SUBDOMAIN` (omit `.duckdns.org`). DuckDNS returns `OK` when the update succeeds. The script contains a secret, so keep it private. Add a five-minute cron entry for the Ubuntu user after verifying the first update:

```sh
crontab -e
```

Add this line, replacing the username if it is not `ubuntu`:

```cron
*/5 * * * * /home/ubuntu/duckdns/update.sh >/dev/null 2>&1
```

DuckDNS's update endpoint format is documented in its [specification](https://www.duckdns.org/spec.jsp).

## 6. Bind Streamlit privately and install Nginx

Edit `docker-compose.yml` on the EC2 instance. Under the `app` service, change the published port from:

```yaml
      - "8501:8501"
```

to:

```yaml
      - "127.0.0.1:8501:8501"
```

This lets only local services on EC2, including Nginx, reach Streamlit. Apply the change:

```sh
sudo docker compose up -d
curl -I http://127.0.0.1:8501
```

Install Nginx and create a reverse-proxy site for Streamlit:

```sh
sudo apt-get update
sudo apt-get install -y nginx
sudo tee /etc/nginx/sites-available/equipment-booking >/dev/null <<'EOF'
server {
    listen 80;
    server_name YOUR_SUBDOMAIN.duckdns.org;

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400;
        proxy_buffering off;
    }
}
EOF
sudo ln -s /etc/nginx/sites-available/equipment-booking /etc/nginx/sites-enabled/equipment-booking
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Replace the sample hostname in the configuration with your DuckDNS hostname. The WebSocket upgrade headers are required for Streamlit's live browser connection. Nginx proxies only Streamlit; the Streamlit server itself calls FastAPI using the private Compose network URL `http://api:8001`.

## 7. Enable HTTPS with Let's Encrypt

Confirm the DuckDNS name resolves to EC2 and inbound TCP 80 and 443 are allowed in the security group. Install Certbot using the Snap method recommended by its official instructions, then let it configure Nginx:

```sh
sudo snap install --classic certbot
sudo ln -s /snap/bin/certbot /usr/local/bin/certbot
sudo certbot --nginx -d YOUR_SUBDOMAIN.duckdns.org
```

Enter an email address when prompted and select the redirect to HTTPS if offered. Validate renewal:

```sh
sudo certbot renew --dry-run
sudo nginx -t
```

Open `https://YOUR_SUBDOMAIN.duckdns.org`. Certbot's Nginx integration installs the certificate configuration and renewal setup; see [Certbot's Nginx instructions](https://certbot.eff.org/instructions?os=snap&ws=nginx). Nginx's proxy headers for WebSocket upgrades are described in the [Nginx documentation](https://nginx.org/en/docs/http/websocket.html).

## 8. Add and test the demo reservations

The repository's seed script inserts these items if they are absent: Canon EOS R6 (Camera, Media room), Sony FE 24-70mm f/2.8 (Lens, Media room), and Wireless microphone kit (Audio, AV cabinet). Run it on the EC2 host if the inventory has not been seeded:

```sh
sudo docker compose run --rm migrate uv run python scripts/seed_equipment.py
```

Use a future date and the configured `APP_TIMEZONE` in chat. For each create, modify, or cancel, review the proposed details and approve the action in the app before expecting a database write.

1. **Create:** Ask to check Canon EOS R6 availability on a future date from 10:00 to 12:00, give a test requester name and purpose, and approve the proposed reservation. Expect a reservation ID after a successful write.
2. **Verify in the dashboard:** Confirm the reservation appears in the dashboard. To verify directly in PostgreSQL, run:

   ```sh
   sudo docker compose exec db psql -U equipment_admin -d equipment_booking
   ```

   Then query the actual schema:

   ```sql
   SELECT r.id, e.name, r.requester_name, r.start_at, r.end_at, r.status
   FROM reservations AS r
   JOIN equipment AS e ON e.id = r.equipment_id
   ORDER BY r.created_at DESC;
   ```

3. **Conflict:** Request the same item and exact interval again, then an overlapping interval such as 11:00–13:00. Both should be rejected as conflicts.
4. **Adjacent interval:** Request the Canon EOS R6 from 12:00–14:00 on the same date. The database uses half-open intervals, so an adjacent booking is allowed if nothing else conflicts.
5. **Different item:** Request the Wireless microphone kit from 10:00–12:00 on the same date. A reservation for the Canon should not block another item.
6. **Missing details:** Ask to book an item without giving the date and interval. The assistant should ask for required details and should not create an incomplete reservation.
7. **Modify and cancel:** Use the reservation ID and matching requester name to request a time change, approve it, and verify the updated row. Then request cancellation, approve it, and verify its status is `cancelled`.

Use a new future date for a clean rerun. The `/health` endpoint only checks whether FastAPI is responding; it does not confirm Groq access or a successful reservation write.

## 9. Fix a Groq `401 Invalid API Key`

If chat logs show `401 Unauthorized` or `Invalid API Key` for Groq, the containers and database can still be healthy while model requests fail. Check the provider configuration and that the API container received a non-empty key without printing the key itself:

```sh
sudo docker compose exec api sh -lc 'test -n "$GROQ_API_KEY" && echo "GROQ_API_KEY is set" || echo "GROQ_API_KEY is missing"'
```

If the value is missing, invalid, expired, or revoked, update the single `GROQ_API_KEY` entry in `.env` with a valid key from the Groq console. Recreate only the API container to load the updated environment:

```sh
sudo docker compose config --quiet
sudo docker compose up -d --force-recreate api
sudo docker compose logs --tail=100 api
```

An environment-only change does not require an image rebuild. Use `sudo docker compose up -d --build` when application code or dependencies have changed.

## 10. Update, stop, and back up

After pulling repository changes, rebuild and restart the services:

```sh
git pull
sudo docker compose up -d --build
sudo docker compose ps
```

The named `postgres_data` volume persists across normal restarts and rebuilds. Back up the database to a file and copy that backup off the EC2 instance:

```sh
mkdir -p "$HOME/backups"
sudo docker compose exec -T db pg_dump -U equipment_admin -d equipment_booking \
  > "$HOME/backups/equipment_booking-$(date +%F-%H%M).sql"
```

Do not run `docker compose down -v` unless you intend to delete the database volume, including reservations and conversation checkpoints. Check AWS Billing for ongoing instance, storage, public IPv4, and data transfer costs when finished.
