# Security policy

## Reporting a vulnerability

Please report security issues **privately** through GitHub's
[private vulnerability reporting](https://github.com/estahn/hass-brunner/security/advisories/new),
not in a public issue. You should get a reply within a week.

Only the latest release is supported; fixes ship as a new release.

## How the integration talks to the display

The BRUNNER touchdisplay runs a VNC server with **no authentication** (security
type "None"). This is how the panel ships and is outside this integration's
control. Anyone who can reach the display's VNC port (5900) on your network can
see and operate the panel, with or without this integration.

To limit that exposure:

- Keep the display on a trusted network or VLAN, and never forward port 5900
  to the internet.
- If your router or firewall allows it, only let your Home Assistant host reach
  the display's port 5900.

The integration only connects to the host and port you configure. It needs no
credentials and sends nothing off your local network.

Screenshots saved by the optional *Save screenshots of every poll* setting
(under `/config/brunner_screenshots/`) show the panel's screens. Treat them
like any other Home Assistant data before you share them, for example in an
issue.
