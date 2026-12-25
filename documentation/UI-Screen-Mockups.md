# DWP UI Screen Mockups

Low fidelity layout decisions for the first UI implementation pass. These wireframes define hierarchy and responsive behavior; the [UI/UX specification](UI-UX-Specification.md) defines tokens, states, and interaction rules.

## Shared shell

```text
WEB (>= 1200 px)                              MOBILE (<= 767 px)
+----------------------+-------------------+  +-----------------------------+
| DWP                  | Page title   User |  | DWP                    User |
|                      +-------------------+  +-----------------------------+
| Workspace navigation | Main content      |  | Scrollable screen content   |
| Explore work         |                   |  |                             |
| My work              | Cards / tables    |  |                             |
| Earnings             |                   |  +-----------------------------+
|                      |                   |  | Home Explore Tasks Wallet  |
+----------------------+-------------------+  +-----------------------------+
```

At tablet widths, collapse the web sidebar to icons and keep labels in tooltips. On mobile, use a compact app bar and persistent bottom navigation. Keep the current role visible on workspace screens.

## Public marketplace

### Web landing and discovery

```text
+--------------------------------------------------------------------------+
| [blue mark] WorkPlatform       Find work   Hire talent          Sign up  |
+--------------------------------------------------------------------------+
| +--------------------------------------+ +-----------------------------+ |
| | THE FUTURE OF WORK                   | |                             | |
| | Work without boundaries.             | | Blue connected talent       | |
| | Connect with global opportunities,   | | network illustration        | |
| | find skilled talent and get work     | |                             | |
| | done seamlessly.                     | |                             | |
| | [Find work]                          | |                             | |
| | [Post a job]                         | |                             | |
| +--------------------------------------+ +-----------------------------+ |
+--------------------------------------------------------------------------+
|                     Explore work categories                               |
| +----------------+ +----------------+ +----------------+                 |
| | AI & Data      | | Development    | | Design         |                 |
| +----------------+ +----------------+ +----------------+                 |
| | Writing        | | Support        | | Marketing      |                 |
| +----------------+ +----------------+ +----------------+                 |
+--------------------------------------------------------------------------+
| Find your kind of work             Search [role, skill, company]          |
```

Use the screenshot composition for the first viewport. Continue with live search and opportunity cards below the category grid.

### Mobile discovery

```text
+-----------------------------+
| WorkPlatform      Sign up   |
| THE FUTURE OF WORK          |
| Work without boundaries.    |
| Connect people with work    |
| [Find work]                 |
| [Post a job]                |
| [Connected worker artwork]  |
| Explore work categories     |
| [AI & Data] [Development]   |
| [Design]    [Writing]       |
| [Support]   [Marketing]     |
| Search opportunities        |
+-----------------------------+
```

On narrow phones, stack the hero text and buttons above the image and use two category columns. Keep opportunity cards below this matching landing composition.
## Signed-in worker workspace

### Web dashboard

```text
+----------------------+---------------------------------------------------+
| WorkPlatform         | Worker dashboard              bell   profile     |
| [Overview]           +---------------------------------------------------+
| Find work            | +-----------------------------------------------+ |
| My tasks             | | Welcome back!                                 | |
| Applications         | | Discover your next opportunity.               | |
| Earnings             | +-----------------------------------------------+ |
| Messages             | +-------------+ +-------------+ +-------------+ |
| Profile              | | Earnings     | | Active tasks| | Accuracy   | |
| Settings             | +-------------+ +-------------+ +-------------+ |
|                      | Recommended opportunities                     |
|                      | [icon] Opportunity title             [amount] |
|                      | [icon] Opportunity title             [amount] |
|                      | [icon] Opportunity title             [amount] |
|                      | Earnings overview + real 7 day chart           |
+----------------------+---------------------------------------------------+
```

Use the deep navy navigation, blue selected item and welcome banner, white outlined metric cards, pale blue work icons, and a single blue final chart bar shown in the supplied reference. Display “Not rated” for accuracy until the platform has a real scoring metric. Use a chart empty state until personal work payments exist.

### Mobile worker home

```text
+-----------------------------+
| Worker dashboard       bell |
| Welcome back!               |
| Discover your next          |
| opportunity.                |
| +----------+ +----------+   |
| | Earnings | | Tasks    |   |
| +----------+ +----------+   |
| +-------------------------+ |
| | Accuracy: Not rated     | |
| +-------------------------+ |
| Recommended opportunities  |
| [icon] Opportunity  [amount]|
| [icon] Opportunity  [amount]|
| Earnings overview           |
| [real chart / empty state]  |
| Overview Tasks Apps Earnings|
+-----------------------------+
```

Keep the same blue/white visual hierarchy on a single scrollable column. Mobile uses a bottom bar for Overview, Tasks, Applications, and Earnings; Find work remains available in the app bar.
## Employer workspace

### Web overview

```text
+----------------------+---------------------------------------------------+
| DWP                  | Organization v     Search       [Post work]      |
| OVERVIEW             +---------------------------------------------------+
| Work listings        | Welcome, [organization]                            |
| Applications         | [Open work] [Applicants] [Active assignments]      |
| Assignments          | Work needing attention                             |
| Reviews              | [Application / submitted work] [Review action]     |
| Organization         | Open listings                                      |
|                      | [Title] [Status] [Applicants] [Deadline] [Open]    |
+----------------------+---------------------------------------------------+
```

### Mobile employer overview

Use an organization switcher in the app bar, one prominent **Post work** action, a horizontal summary strip, and stacked listing/application cards. Do not place dense candidate tables on narrow screens; open a focused candidate detail route instead.

## Task execution and review

### Desktop execution

```text
+---------------------------+-----------------------------------------------+
| Task title Â· status       | Artifact / task tool                          |
| Instructions              |                                               |
| Requirements              | image, video, document, or category tool      |
| Reference files            |                                               |
| Deadline and progress      |                                               |
| [Save progress]            | [Attach deliverable] [Submit for review]      |
+---------------------------+-----------------------------------------------+
```

### Mobile execution

Show a compact status bar, collapsible instructions, the artifact viewer/tool, and a sticky bottom action area. The review screen presents the submitted artifact first, then the review history and **Approve**, **Request revision**, and **Dispute** actions according to the signed-in role.

## First build sequence

1. Apply the shared blue palette, typography, and component states to the existing public web and Flutter marketplace.
2. Build worker overview and task list against assignments, applications, and wallet endpoints.
3. Build employer overview and listing/application management against existing organization and work endpoints.
4. Build task execution and review layouts around the current submission and review API.

