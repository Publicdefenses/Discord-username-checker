👻 PublicDefenses — Discord Username Checker (Sniper)

A cross-platform Discord username checking and monitoring tool built by PublicDefenses.

Sniper combines a classic terminal interface with a modern locally hosted web dashboard, batch operations, proxy configuration, session monitoring, and result history.

🖥️ Platform Compatibility

Platform	Compatibility
Android / Termux	Tested
Windows 10	Tested
Linux	Expected to work; not officially tested

Android users: Root access is NOT required.

⸻

✨ Features

1. Dual Interface System

When Sniper launches, you can choose between two interfaces.

Classic Terminal

* Original terminal-based interface.
* Checking progress and statistics.
* Results and session information.
* Terminal-based controls.

Modern Web Dashboard

* Locally hosted web interface.
* Modern security-dashboard-inspired design.
* Live session statistics.
* Batch operation monitoring.
* Results and activity views.
* Database history.
* Saved settings and configuration.
* Startup update notification explaining changes and ongoing fixes.

The web dashboard runs locally on your device. It does not require a public server or hosting subscription.

2. Batch Operations

* Process usernames from a checking queue.
* Track completed and pending entries.
* Display checking results.
* Record response times.
* Monitor session progress.
* Keep a history of results.
* Avoid automatically restarting completed batches.

3. Proxy Support

Sniper includes additional proxy configuration support.

Bring Your Own Proxy (BYOP)

* Configure your own proxy details.
* Optional proxy usage.
* No proxy subscription is included.
* Users supply and manage their own proxies.
* Proxy configuration is separate from the checking process.

Only use proxies you own or are authorized to use. Proxy support does not bypass Discord rate limits or access restrictions.

4. Results and Database History

* Track checking results.
* Record response times.
* Maintain database history.
* View session activity.
* Keep failed requests separate from confirmed results.

5. Webhook Notifications

Webhook functionality is part of the project.

The Webhook Center on the web dashboard is temporarily disabled while we investigate and repair its configuration and testing functionality.

⸻

🚧 Current Bugs, Errors & Fixes in Progress

We want to be transparent about the current development status. Some features are temporarily disabled because they need additional work.

1. Web Single Checker

Under maintenance

Current issue:

* The web-based Single Checker is temporarily unavailable.
* Its web API checking endpoint is disabled while the functionality is being repaired.
* We are working on restoring reliable checking and accurate result reporting.

What we’re fixing:

* Single-check functionality.
* Request and response handling.
* Accurate availability reporting.
* Error handling and response-time reporting.

2. Webhook Center

Under maintenance

Known error encountered:

HTTP 400 — Bad Request
Discord Error Code: 50067
Invalid request origin

What we’re fixing:

* Webhook configuration.
* Webhook testing.
* Discord request compatibility.
* Request header handling.
* Proper delivery confirmation.
* Error reporting when Discord rejects a request.

The goal is to ensure the dashboard only reports successful delivery when Discord actually confirms it.

Important: Existing saved webhook configuration is preserved. The temporary maintenance status does not mean your saved webhook settings have been intentionally deleted.

3. Dashboard Maintenance

While these features are being repaired:

* Single Checker remains visible with a FIXING indicator.
* Webhook Center remains visible with a FIXING indicator.
* Related web API actions are temporarily blocked.
* Batch Operations remain available.
* Results and Database History remain available.
* Existing settings and saved configuration are preserved.

We would rather temporarily disable an unreliable feature than pretend it is working correctly.

⸻

📥 Installation Guide

📱 Android — Termux

Tested No root required

Requirements

* Android device.
* Termux.
* Git.
* Python 3.13 or newer, if available and supported by the dependencies.
* Internet connection.

Step 1 — Update Termux

pkg update && pkg upgrade -y

Step 2 — Install Git and Python

pkg install git python -y

Step 3 — Clone the repository

git clone https://github.com/Publicdefenses/Discord-username-checker.git

Step 4 — Enter the project directory

cd Discord-username-checker

Step 5 — Install requirements

pip install -r requirements.txt

Step 6 — Launch Sniper

python sniper.py

When the program starts, choose your preferred interface.

No root access, bootloader unlocking, or Android system modifications are required.

⸻

💻 Windows 10

Tested need fixing 

Requirements

* Windows 10.
* Python 3.13 or newer.
* Internet connection.

Step 1 — Download the project

Visit:

https://github.com/Publicdefenses/Discord-username-checker

Download the repository ZIP and extract it.

Step 2 — Install Python

Download Python:

https://www.python.org/downloads/

Install Python 3.13 or newer. Python 3.14.x is recommended if all project dependencies support it.

During installation, enable:

Add Python to PATH

Step 3 — Install requirements

Open the extracted project folder and run:

requirements.cmd

This installs the project’s required Python dependencies.

Step 4 — Start Sniper

Double-click:

sniper.py

Alternatively, open Command Prompt in the project folder:

python sniper.py

Step 5 — Select your interface

Choose:

* Classic Terminal
* Modern Web Dashboard

⸻

🐧 Linux

Not officially tested

Linux compatibility is expected but has not yet been independently confirmed.

Requirements

* Linux distribution.
* Python 3.13 or newer.
* Git.
* Internet connection.

Install Git and Python using your distribution’s package manager.

Clone the repository:

git clone https://github.com/Publicdefenses/Discord-username-checker.git

Enter the folder:

cd Discord-username-checker

Create a virtual environment:

python3 -m venv .venv

Activate it:

source .venv/bin/activate

Install requirements:

python -m pip install -r requirements.txt

Launch:

python sniper.py

⸻

🔒 Security & Privacy

* No Android root access required.
* No bootloader unlocking required.
* Dashboard runs locally.
* No proxy subscription is included.
* Users provide their own proxy configurations.
* Keep webhook URLs and credentials private.
* Failed network requests must never be treated as successful checks.
* Respect Discord’s rate limits and service rules.

⸻

❓ Troubleshooting

Python is not recognized on Windows

Reinstall Python and enable Add Python to PATH.

Requirements fail to install

Check your Python version, internet connection, and project dependencies.

Termux cannot find sniper.py

Make sure you are inside the correct directory:

cd Discord-username-checker

Dashboard does not open

Check that Sniper started successfully and that the local dashboard server is running.

Webhook Center reports an error

The web Webhook Center is currently under maintenance. The HTTP 400 / Discord 50067 error is one of the issues being investigated.

⸻

🔗 Official Links

GitHub Repository

https://github.com/Publicdefenses/Discord-username-checker

Git Clone

git clone https://github.com/Publicdefenses/Discord-username-checker.git

Python Downloads

https://www.python.org/downloads/

⸻

👻 About PublicDefenses

Sniper is developed by PublicDefenses.

We are continuously working on improvements, bug fixes, interface upgrades, and additional functionality.

Thank you for testing the project, reporting bugs, and supporting development.

More updates are coming.
