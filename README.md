# Aaha Bhojanam Local Edition

A Windows desktop launcher for a hotel or restaurant computer. The React screens and API workflows are reused from the prototype; business data stays in a local SQLite file. MongoDB Atlas and payment gateway accounts are not required.

## Install

1. Copy the `AahaBhojanam-Setup.zip` package to the Windows hotel computer and extract it.
2. Double-click `Install-AahaBhojanam.cmd` and follow the prompts. The installer installs Python/Node if needed, downloads the app dependencies, builds the screens, creates a private local config and SQLite data directory, and adds desktop shortcuts. The first install needs internet access and may request Windows administrator approval to add the LAN firewall rule.
3. Save the one-time manager password shown at the end of installation.
4. Double-click **Aaha Bhojanam** on the desktop. It opens in an Edge app window. Use **Stop Aaha Bhojanam** when you are shutting down the server.

If setup stops, its progress and error are saved to `%LOCALAPPDATA%\AahaBhojanam\installer.log`.

The installer binds the app to all network interfaces on port 8765 and adds an inbound firewall rule scoped to Windows Private networks and the local subnet. Keep the hotel Wi-Fi or wired LAN set to **Private**. Do not forward this port from the internet.

## Connect staff and customer devices

On the hotel computer, open **Aaha Bhojanam**. The address bar shows the LAN URL, for example `http://192.168.x.x:8765`. Other devices on the same hotel Wi-Fi can open that same address. Print table QR codes from the app while using this LAN URL so the codes point to the hotel computer, not `localhost`.

Ask the network administrator to reserve the computer's IP address in DHCP. If its IP changes, staff should use the new address and table QR codes may need to be printed again. Client devices and the host should be on the same private network.

The local network edition uses HTTP. Keep it on a trusted hotel network; use HTTPS if the app will be exposed beyond that LAN. SMS verification and online payment providers are disabled. Staff record payments manually. Customer ordering can be enabled in restaurant settings; without an SMS provider, leave OTP verification off and have waiters assist guests.

## Kitchen order delivery

In **Manage → Settings**, choose **Kitchen to-do list** or **Print kitchen tickets automatically**. The to-do list is for a kitchen phone or computer. Printer mode discovers Windows printers installed on the manager computer running this local edition; select the kitchen thermal printer and choose 58 mm or 80 mm paper. Use **Test print** before service. Waiter orders print as price-free kitchen tickets. Keep the printer online and paper loaded. If the app is hosted on Oracle Cloud or another remote server, a hotel-side print bridge will be required because the cloud VM cannot access a printer attached to the manager computer.

## Bill printing

In **Manage → Settings**, select the main bill printer and its 58 mm or 80 mm paper width, then send a test print. Waiters can open a bill PDF or send an open bill or paid receipt to that printer from their device; the print job is handled by the computer running this local edition.

## Local data and backups

The SQLite database and private configuration live under `%LOCALAPPDATA%\AahaBhojanam\data` and `%LOCALAPPDATA%\Programs\AahaBhojanam\backend\.env`. The installer creates starter tables and menu data. Update the hotel name, address, staff, tables, and menu from **Manage** after the first login.

To back up, stop the app and copy `%LOCALAPPDATA%\AahaBhojanam\data` to a protected backup location. Never share the `.env` config file: it contains the manager password and signing secrets.

## Developer run

For development in the source checkout, use `run-local.ps1`. The install flow described above is the Windows local-network workflow. Source code is in `backend/` and `frontend/`; the SQLite adapter is `backend/sqlite_store.py`.
