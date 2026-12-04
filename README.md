# Aaha Bhojanam — EC2 edition

This is the Linux deployment target for an AWS EC2 Ubuntu instance. It builds the same frontend and backend as the Windows local edition, stores the SQLite database in a persistent Docker volume, and uses Caddy to provide HTTPS for a DNS hostname.

## Requirements

- An Ubuntu EC2 instance with Docker Engine and Docker Compose plugin installed.
- A DNS name pointing to the instance's public IP.
- EC2 security group inbound rules for TCP 80 and 443. Keep port 8000 closed to the internet; the app is only exposed internally to Caddy.
- The project source copied or checked out on the instance.

## Configure and start

From the `AahaBhojanam-EC2` project directory:

```bash
cp .env.example .env
```

Edit `.env`: use the DNS name from your domain, set the restaurant details, choose a unique admin email and password, and replace the three secret placeholders. Generate random secret values with `openssl rand -hex 32`. Do not commit or share `.env`.

Then build and start:

```bash
docker compose up -d --build
docker compose logs -f app caddy
```

Open `https://<your-domain>` and sign in with the admin credentials from `.env`. The app creates a starter restaurant, menu, and tables on first launch. Set up staff, hotel details, tables, and the menu before handing the URL to a client.

## SQLite data and recovery

SQLite lives in the persistent Docker volume `aaha-bhojanam-ec2_app_data`, separate from the app container. Rebuilding or updating the container keeps that volume. Back up while the app is stopped:

```bash
docker compose stop app
docker run --rm -v aaha-bhojanam-ec2_app_data:/data -v "$PWD/backups:/backup" alpine tar czf /backup/aaha-data-$(date +%F-%H%M).tar.gz -C /data .
docker compose start app
```

Keep encrypted copies of backups outside the EC2 instance. A volume on one instance is not a backup and does not protect against instance or account loss. Restore by stopping the app and extracting a selected archive into the `aaha-bhojanam-ec2_app_data` volume.

## Kitchen and bill printing

The EC2 app sends print jobs through an outbound-only Windows print bridge on the manager computer. The bridge connects to EC2 over HTTPS, reports its installed Windows printers, and sends kitchen tickets and receipts to the selected queues. EC2 does not need an inbound connection to the hotel network.

1. Set `PRINT_BRIDGE_TOKEN` in `.env` to a private random value of at least 32 characters. Keep port 8000 closed; the bridge uses HTTPS on port 443.
2. Copy `print-bridge` to the Windows manager computer. Create `bridge.env` from `bridge.env.example` and set the public HTTPS app URL, restaurant ID (shown on the manager login/profile), and the same bridge token.
3. Run `Start-PrintBridge.ps1` in PowerShell. Leave that process running during service. The bridge needs Python and the installed thermal-printer drivers; its first run installs pywin32.
4. In **Manage → Settings**, refresh the page, choose Kitchen to-do list or automatic kitchen tickets, choose 58 mm or 80 mm, and use **Test print**. Configure the main bill printer separately, then test it.
5. Waiters can print an open bill or paid receipt through the main bill printer and can view/download a PDF for a paid receipt.

The bridge makes outbound HTTPS requests only and uses the shared random token for authentication. Keep `bridge.env` private. Printing requires the manager computer and printer to be online; queued jobs retry after a bridge restart. A print job can be repeated if the computer loses connection after printing but before confirming receipt.

## Update the app

Back up SQLite first, then pull/copy the updated source and run `docker compose up -d --build`. The database volume persists across image rebuilds. Avoid running multiple app containers against the same SQLite file.

## Important limits

This is a single-instance pilot setup: one EC2 app container and one SQLite database. Keep the instance and domain secured, maintain off-instance backups, and test recovery before using it for live hotel operations. Do not expose port 8000 or run this deployment over plain HTTP for client use.
