DISCORD CHECKER

NEW FIX VERSION FOR PC win10/11 / termux 

https://github.com/Publicdefenses/Discord-username-checker/releases/tag/Discord


A free, open-source Discord username availability checker.

Developed by PublicDefenses

DISCORD CHECKER is an open-source Python project designed to make checking Discord username availability accessible to everyone. The goal is to provide a useful, straightforward tool without forcing people to pay for basic functionality or locking useful features behind unnecessary subscriptions.

This project is being developed by one independent developer with the assistance of AI. We believe in being transparent about how the project is made, what works, what is still being developed, and what needs improvement.

This is the first public release, and there is much more planned.

⸻

What does DISCORD CHECKER do?

The current version provides a command-line username availability checker with asynchronous requests and result tracking.

Current features

* Check individual Discord usernames.
* Check multiple usernames from a text file.
* Run asynchronous username checks.
* Configure concurrency.
* Configure request delays.
* Configure request timeouts.
* Handle HTTP 429 rate-limit responses with retry and backoff handling.
* Load usernames from custom wordlists.
* Save available usernames to timestamped result files.
* Save taken usernames to timestamped result files.
* Record errors in JSON files.
* Display progress while checking.
* Run without the progress display using --no-progress.
* Choose an output directory.
* Use command-line arguments instead of navigating complicated menus.

The project is designed to be lightweight and usable from a regular terminal.

⸻

Compatibility & Testing

One of the main goals of this project is to make DISCORD CHECKER available to as many people as possible.

We do not want this to be an Android-only project. We want people using computers, phones, and other Python-compatible environments to have the opportunity to use it.

Platform	Current status
Android / Termux	Tested by the developer
Windows 10 / 11	Compatibility testing works
Linux distributions	Compatibility testing works
macOS	Compatibility testing needed 
Other Python-compatible environments	Compatibility testing needed

Important: Android Termux is the environment currently tested by the developer. Other platforms are welcome to try the project, but their compatibility has not yet been confirmed.

The project uses Python and cross-platform libraries. However, different terminal environments, Python installations, permissions, and network configurations can affect compatibility.

Run into an error?

If you decide to try DISCORD CHECKER and run into any problems, please don’t hesitate to let us know!

Please report errors, bugs, and compatibility problems in the GitHub Issues section.

When submitting an issue, please include:

* Your device and operating system.
* Your Python version.
* What you were trying to do.
* The error message or screenshot, with private information removed.

We’ll review reported issues, investigate what’s causing them, and work on fixes and improvements.

Even if your device or operating system isn’t fully supported yet, we’d still appreciate you testing it. Your feedback helps us expand compatibility and make the project better for everyone.

If something doesn’t work right now, that doesn’t mean it will stay that way. Expanding support for more devices and environments is part of our ongoing development.

⸻

Installation

Requirements

* Python 3.10 or newer
* Internet connection
* aiohttp

Install dependencies

python -m pip install aiohttp

Download the project

git clone 
https://github.com/Publicdefenses/Discord-username-checker.git


cd the folder or if you downloaded .py do nano sniper.py paste the code after that python sniper.py if you don’t have everything, it will automatically download it for you and then it will start up

Run

python sniper.py

Check one username

python sniper.py -u example

Check usernames from a file

python sniper.py -f usernames.txt

Additional options

python sniper.py --help

⸻

Current development status

We want to be upfront about the current release.

The developer has tested the core functionality on Android Termux. The first public release is still being improved, and not every feature or platform has been independently verified.

Known limitations

* The webhook functionality is not working correctly yet and is being investigated for a future update.
* Windows, Linux, and macOS compatibility still need testing.
* Discord can change or restrict the endpoint used by this project.
* An availability result does not guarantee that Discord will allow a username to be claimed.

We would rather tell people about a problem than pretend it does not exist.

⸻

What’s coming next?

The first release is only the beginning. There are several improvements we want to work on.

Planned features

1. Webhook system rebuild

* Rebuild the notification system.
* Add more reliable webhook delivery.
* Improve error reporting.
* Add webhook testing.
* Improve notification settings.
* Make delivery status easier to understand.

2. Built-in wordlist generator

* Generate three-character usernames.
* Generate four-character usernames.
* Generate lowercase letter combinations.
* Generate alphanumeric combinations.
* Support custom character sets and lengths.
* Save generated wordlists automatically.
* Include duplicate prevention and generation progress.

3. Better monitoring

* Improve continuous monitoring.
* Improve queue management.
* Improve result tracking.
* Add more monitoring controls.
* Improve recovery and error handling.

4. Improved terminal interface

* More detailed statistics.
* Better progress reporting.
* Cleaner output.
* More useful diagnostics.
* Easier configuration.

5. Expanded platform support

* Test Windows compatibility.
* Test Linux distributions.
* Test macOS.
* Improve installation instructions for different environments.
* Investigate compatibility problems reported by users.

6. More features and improvements

* Better configuration options.
* Improved performance and reliability.
* More useful result management.
* Better documentation.
* Community-requested features.

These are development goals, not promises that every feature is already available in version 1.0.0.

⸻

Why is this project free?

Honestly, one of the reasons I started working on this project is that I got tired of seeing useful tools and features being locked behind subscriptions, payments, and unnecessary restrictions.

I don’t think everyone should have to pay just to access a useful developer tool.

I want DISCORD CHECKER to remain accessible, and I want people to be able to use it, learn from it, contribute to it, and suggest improvements.

There is no reason a small independent project cannot aim to provide useful features without charging people for everything.

⸻

Transparency about AI

This project is developed by one person using AI assistance.

We are not going to hide that or pretend that every line of code was written without AI.

AI is used as a development assistant for things like:

* Code improvements.
* Debugging assistance.
* Feature development.
* Documentation.
* Testing ideas.
* Troubleshooting.

The project direction, decisions, testing, and responsibility for releases remain with the developer.

We believe being honest about AI assistance is better than pretending otherwise.

⸻

Responsible use

This project is intended for username availability checking and educational development purposes.

Please respect Discord’s Terms of Service, API restrictions, and rate limits. Do not use the project to flood Discord’s services, bypass restrictions, or automate activity in ways that violate its rules.

Availability checks are not a guarantee that a username can be registered or claimed.

⸻

Contributing

Contributions, bug reports, compatibility reports, and feature suggestions are welcome.

If you find a problem, open a GitHub issue and provide enough information for us to investigate it.

We are especially interested in reports from Windows, Linux, and macOS users as we work toward broader platform support.

⸻

Final note

DISCORD CHECKER is an independent project, and this is just the beginning.

There is one developer, one AI assistant, and a lot of work still ahead.

We want to keep improving the project, add more useful features, expand compatibility, and make it accessible to people who do not want to pay for every tool they use.

More features are coming. More improvements are coming. And we are just getting started.

Thank you to everyone who checks out the project, reports bugs, tests it on different devices, and helps us improve it.

— PublicDefenses
