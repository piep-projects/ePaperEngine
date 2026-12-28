# Dashboard

Everything on this page is about the **Lovelace card** — the daily glance, next
to the weather and the house technology. Setting things up happens in the
sidebar panel; the card is for looking and for the one decision a household
makes daily: *what should be on the wall right now?*

## Adding it

The card registers its own resource, so there is **nothing** to add under
**Settings → Dashboards → Resources**.

1. Open a dashboard, **Edit dashboard → Add card**
2. Search for **ePaperEngine** in the picker

Or in YAML:

```yaml
type: custom:epaperengine-card
```

## Configuration

Two keys, and one of them is the type. There is no visual editor — there is
nothing to configure that is worth one.

| Key | | |
|---|---|---|
| `type` | required | `custom:epaperengine-card` |
| `title` | optional | the heading; defaults to `ePaperEngine` |

```yaml
type: custom:epaperengine-card
title: The wall
```

The card takes no `entity`. It reads the whole state over its own WebSocket
connection and polls every 15 seconds — the same interval the panel uses.

## What it shows

From top to bottom, and most of it only when there is something to say:

**A red strip — only on a real fault.** `push_failed`, `render_failed`, or the
add-on being unreachable. It names the fault, the technical line, and — if a
picture is still hanging — which view that is. **`unchanged` is not a fault**
and never puts the strip up.

**An orange strip while a view is pinned by hand**, with the time left on the
override.

**What is on the wall**: the view, since when, **why** it was chosen (schedule,
manual, guest mode, fallback), and when the last push happened. If the last run
came back `unchanged`, it says so — "image unchanged, nothing pushed" is the
normal outcome, not a warning.

**Next change**, when one is scheduled.

**A guest strip**, when guest mode is on: since when, and the one button that
ends it — *Visitors have left*.

**The preview**, collapsed. The card stays small and grows when asked.

**The chips**: *Automatic*, then Calendar, Recipes, Photos, Guests. Pressing one
overrides the priority for `manual_timeout_h` hours; *Automatic* hands it back
immediately. The error view has no chip — it is not something anyone chooses.

**Open calendar** shows the calendar full screen, see below.

The **gear** in the header opens the sidebar panel. The **Dashboard** button in
the panel's own header leads back — to the very dashboard the gear was pressed
on. When the panel was opened straight from the sidebar it leads to the
dashboard the card was last seen on, and failing that to the default dashboard.
Without it the panel is a dead end as soon as the sidebar is collapsed, which on
a tablet is the normal case.

## The calendar on a phone or a computer

The calendar page as a picture, drawn exactly like the one for the wall —
**whatever hangs there right now**. Opening it never changes the wall. Three
ways lead to it:

- the **Open calendar** button on the card
- the **Wall calendar** entry in the sidebar
- an icon on a phone's home screen: the page has the address
  `/epaperengine-calendar`, and the Home Assistant app opens
  `homeassistant://navigate/epaperengine-calendar`. On an iPhone, make a shortcut
  that opens this URL and add it to the home screen. On Android, the app's own
  shortcut manager takes the path.

The last picture appears first, with its time, and is replaced once a fresh one
is drawn. How long that takes depends mostly on how fast the calendars answer.

Zoom with two fingers or a double tap. Held upright, a phone gets a button that
turns the picture to fill the screen, which also helps when rotation is locked.
Where the browser offers it, there is a full screen button. The **X** or Esc
leads back to the dashboard.

This needs both halves: integration 0.26.0 and add-on 0.28.0, or newer.

### Without the Home Assistant app

A shortcut can show the calendar on its own. Closing it leads back to the home
screen, not into the Home Assistant app. In the panel, under **Calendar →
Calendar as a picture address**, press **Create address** and copy it. **Shows**
decides what the address delivers:

| | |
|---|---|
| **Page with rotate button and zoom** | the calendar in a small page, for a shortcut with the action that shows a web page in a window of its own (German: *Webdarstellung anzeigen*) |
| **Picture only**, turned sideways or upright | the bare PNG, for example for **Get Contents of URL** followed by **Quick Look** |

Then add the shortcut to the home screen. That window does not rotate with the
phone, which is what the button is for. The picture is redrawn every 15 minutes.

**Whoever knows the address sees your calendar, without a login.** There is none
until an administrator creates one. **New address** makes the old one useless,
**Switch off** removes it. Away from home it works only if Home Assistant can be
reached from outside.

This needs integration 0.28.0 and add-on 0.29.0, or newer.

## What is deliberately not on it

Three absences, and each is a rule rather than an omission:

- **No refresh button.** The timed net runs every 15 minutes and pushes only
  when the image really changed, so the button would only start what is about to
  happen anyway. The rule that follows: *no control on this card does merely
  what the system does by itself* — hence also no "retry" and no "test
  connection". The two wall buttons for the exceptional cases live on the
  panel's overview page.
- **No "display reachable" lamp in the normal case.** A lamp that is always
  green carries no information. Only the fault reports itself.
- **The preview is collapsed.** A dashboard card that is mostly a picture pushes
  everything else off the screen.

The one control that looks like an exception is *Visitors have left*, and it is
not one: guest mode is exempt from the automatic fallback, so **nothing ends it
on its own** — and the Guests chip switches it on for anybody in the house.
Without the counterpart it would be a thing the household can start and only an
administrator can stop.

## Card or panel?

| | |
|---|---|
| **Card** | what is on the wall, and changing it — for everybody, every day |
| **Panel** (sidebar) | calendars, recipe selection, photos, the guest greeting, and every setting — mostly administrator territory |

See [Automations & services](automationen.md) for the entities and services
behind both.
